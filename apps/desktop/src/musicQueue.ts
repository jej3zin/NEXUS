export type Repeat="off"|"all"|"one";
export function nextMusicIndex(size:number,index:number,direction:number,repeat:Repeat,automatic=false):number|null {
 if(!Number.isInteger(size)||size<1||!Number.isInteger(index)||index<0||index>=size||(direction!==1&&direction!==-1))return null;
 if(automatic&&repeat==="one")return index;
 const next=index+direction;
 return next>=0&&next<size?next:repeat==="all"?(next+size)%size:null;
}
export function shuffleMusicRemaining<T>(tracks:readonly T[],index:number,random:()=>number=Math.random):T[]{
 const next=[...tracks],start=Math.max(0,index+1);
 for(let i=next.length-1;i>start;i--){const j=start+Math.floor(random()*(i-start+1));[next[i],next[j]]=[next[j],next[i]];}
 return next;
}
