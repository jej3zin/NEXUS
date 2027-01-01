type Read = () => Promise<unknown>;
type Check = (read: Read) => Promise<void>;
type Waiting = Map<Check, ReturnType<typeof setTimeout>>;

// One schedule per desktop transport. Only checks already waiting when the
// first timer fires may share that read. No result or in-flight cache.
export function createAuditSchedule(read: (project:string) => Promise<unknown>) {
  const waiting=new Map<string,Waiting>();

  function schedule(project:string, delay:number, check:Check) {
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

  return {read,schedule};
}

export type AuditSchedule = ReturnType<typeof createAuditSchedule>;
