type Read = () => Promise<unknown>;
type Check = (read: Read) => Promise<void>;
type Waiting = Map<Check, ReturnType<typeof setTimeout>>;
type Fail = (reason:unknown)=>void;

// One schedule per desktop transport. Only checks already waiting when the
// first timer fires may share that read. No result or in-flight cache.
export function createAuditSchedule(read: (project:string) => Promise<unknown>) {
  const automatic=new Map<string,Waiting>();
  const retries=new Map<string,Waiting>();
  const active=new Map<Fail,{project:string; since:number}>();
  let sequence=0;

  // Order by dispatch, never by completion. A pending recheck still displays
  // the previous evidence until the new read has actually been validated.
  function begin(project:string,fail:Fail) {
    const order=++sequence;
    if (!active.has(fail)) active.set(fail,{project,since:order});
    return order;
  }

  function confirm(fail:Fail,order:number) {
    const view=active.get(fail);
    if (view) view.since=order;
  }

  function invalidate(project:string,order:number,reason:unknown) {
    for (const [fail,view] of [...active]) {
      if (view.project===project && view.since<=order) fail(reason);
    }
  }

  function schedule(project:string, delay:number, check:Check, retry=false) {
    const waiting=retry ? retries : automatic;
    const group:Waiting=waiting.get(project) ?? new Map();
    waiting.set(project,group);

    const timer=setTimeout(()=>{
      if (waiting.get(project)!==group) return;
      waiting.delete(project);
      let pending:Promise<unknown>|undefined;
      // Each observer checks its own deadline first. If all have expired,
      // there is no request. A synchronous transport error is shared too.
      const once=()=>pending ??= Promise.resolve().then(()=>read(project));
      for (const [run,handle] of group) {
        clearTimeout(handle);
        void run(once);
      }
      group.clear();
    },delay);

    group.set(check,timer);
    return ()=>{
      clearTimeout(timer);
      group.delete(check);
      if (!group.size && waiting.get(project)===group) waiting.delete(project);
    };
  }

  return {read,schedule,begin,confirm,invalidate,release:(fail:Fail)=>active.delete(fail)};
}

export type AuditSchedule = ReturnType<typeof createAuditSchedule>;
