export type NoticeCategory="info"|"success"|"evolution"|"warning"|"error"|"authorization";
export type Notice={id:string;category:NoticeCategory;title:string;message:string;at:number;critical?:boolean;source?:string;read?:boolean;dismissed?:boolean;count?:number;resolved?:string};
export const noticeDurations:Record<NoticeCategory,number>={info:4000,success:3000,evolution:3000,warning:6000,error:8000,authorization:Infinity};
export const positions=["top-left","top-center","top-right","bottom-left","bottom-center","bottom-right"] as const;
export type NoticePosition=typeof positions[number];
export type NoticePreferences={position:NoticePosition;visual:boolean;sound:boolean;voice:boolean;native:boolean;group:boolean;quiet:boolean};
export const noticeDefaults:NoticePreferences={position:"top-right",visual:true,sound:true,voice:true,native:true,group:true,quiet:false};
export const noticeEvent="nexus:notification";
export function notify(category:NoticeCategory,title:string,message:string,options:Pick<Notice,"source"|"critical">={}){
 window.dispatchEvent(new CustomEvent<Notice>(noticeEvent,{detail:{id:crypto.randomUUID(),category,title,message,at:Date.now(),...options}}));
}
export function pending(n:Notice){return !n.resolved&&(n.category==="authorization"||n.critical===true);}
export type NoticeCounts = {attention: number; pending: number};
export function countNotices(notices: Notice[]): NoticeCounts {
  let attention = 0;
  let unresolved = 0;
  for (const notice of notices) {
    const requiresDecision = pending(notice);
    if (!notice.read || requiresDecision) attention++;
    if (requiresDecision) unresolved++;
  }
  return {attention, pending: unresolved};
}
export function mergeNotice(list:Notice[],n:Notice,group:boolean):Notice[]{
 if(list.some(x=>x.id===n.id))return list;
 const old=group&&!pending(n)?list.find(x=>!pending(x)&&!x.dismissed&&x.category===n.category&&x.title===n.title&&x.message===n.message&&n.at-x.at<10000&&n.at>=x.at):undefined;
 return old?list.map(x=>x.id===old.id?{...n,count:(old.count??1)+1}:x):[n,...list];
}
export function readNotices():Notice[]{
 try{const p=JSON.parse(localStorage.getItem("nexus.notifications.v1")??"[]");return Array.isArray(p)?p.filter(n=>n&&typeof n.id==="string"&&Object.hasOwn(noticeDurations,n.category)&&typeof n.title==="string"&&typeof n.message==="string"&&Number.isFinite(n.at)):[];}catch{return [];}
}
export function readNoticePrefs():NoticePreferences{
 try{const p=JSON.parse(localStorage.getItem("nexus.notifications.preferences.v1")??"null");if(!p)return {...noticeDefaults};const next={...noticeDefaults};for(const k of ["visual","sound","voice","native","group","quiet"] as const)if(typeof p[k]==="boolean")next[k]=p[k];if(positions.includes(p.position))next.position=p.position;return next;}catch{return {...noticeDefaults};}
}
