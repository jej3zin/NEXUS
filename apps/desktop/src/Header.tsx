import {useEffect,useState,type ReactNode} from "react";
import {createPortal} from "react-dom";
import {Settings2,type LucideIcon} from "lucide-react";
type Region="left"|"center"|"right";
type Shortcut={id:string;region:Region;visible:boolean;label:boolean};
type Item={id:string;label:string;icon:LucideIcon;action:()=>void;selected?:boolean;badge?:number};
const regions:Region[]=["left","center","right"];
const names={left:"Esquerda",center:"Centro",right:"Direita"};
const key="nexus.home.header.v1";
function defaults(items:Item[]):Shortcut[]{return items.map(item=>({id:item.id,region:item.id==="settings"?"left":item.id==="fullscreen"?"right":"center",visible:true,label:false}));}
function load(items:Item[]):Shortcut[]{
 const initial=defaults(items);
 try{
  const saved=JSON.parse(localStorage.getItem(key)??"null");
  if(!Array.isArray(saved))return initial;
  const found=new Set<string>();const result:Shortcut[]=[];
  for(const p of saved){if(!p||typeof p.id!=="string"||found.has(p.id)||!items.some(i=>i.id===p.id)||!regions.includes(p.region))continue;
   found.add(p.id);result.push({id:p.id,region:p.region,visible:p.visible!==false,label:p.label===true});}
  return [...result,...initial.filter(p=>!found.has(p.id))];
 }catch{return initial;}
}
export function Header({items,children,settingsTarget,onCustomize}:{items:Item[];children?:ReactNode;settingsTarget:HTMLElement|null;onCustomize:()=>void}){
 const [shortcuts,setShortcuts]=useState(()=>load(items));
 useEffect(()=>{try{localStorage.setItem(key,JSON.stringify(shortcuts));}catch{/* session-only */}},[shortcuts]);
 function change(id:string,patch:Partial<Shortcut>){setShortcuts(old=>old.map(s=>s.id===id?{...s,...patch}:s));}
 function move(id:string,direction:number){setShortcuts(old=>{const a=[...old];const i=a.findIndex(s=>s.id===id);if(i<0)return old;const peers=a.map((s,n)=>s.region===a[i].region?n:-1).filter(n=>n>=0);const j=peers[peers.indexOf(i)+direction];if(j===undefined)return old;[a[i],a[j]]=[a[j],a[i]];return a;});}
 return <header className="topbar spectral-header">
  {regions.map(region=><nav key={region} className={"spectral-nav spectral-nav-"+region} aria-label={"Atalhos — "+names[region]}>
   {shortcuts.filter(s=>s.region===region&&s.visible).map(s=>{const item=items.find(i=>i.id===s.id);if(!item)return null;const Icon=item.icon;return <button key={s.id} type="button" className={item.selected?"selected":undefined} aria-current={item.selected?"page":undefined} aria-label={item.label} title={item.label} onClick={item.action}><Icon size={19} aria-hidden="true"/>{s.label&&<span>{item.label}</span>}{!!item.badge&&<span className="header-unread" aria-hidden="true">{item.badge>99?"99+":item.badge}</span>}</button>;})}
   {region==="right"&&children}
  </nav>)}
  <button type="button" className="header-settings-link" aria-label="Personalizar cabeçalho" title="Personalizar cabeçalho" onClick={onCustomize}><Settings2 size={17}/></button>
  {settingsTarget&&createPortal(<div className="central-header-settings">
    <strong>Personalizar atalhos</strong>
    {shortcuts.map(s=><div key={s.id} className="header-customize-row"><label><input type="checkbox" checked={s.visible} onChange={e=>change(s.id,{visible:e.target.checked})}/>{items.find(i=>i.id===s.id)?.label}</label>
     <select aria-label={"Posição de "+s.id} value={s.region} onChange={e=>change(s.id,{region:e.target.value as Region})}>{regions.map(r=><option key={r} value={r}>{names[r]}</option>)}</select>
     <label><input type="checkbox" checked={s.label} onChange={e=>change(s.id,{label:e.target.checked})}/>Nome</label>
     <button type="button" aria-label={"Mover "+s.id+" para trás"} onClick={()=>move(s.id,-1)}>←</button><button type="button" aria-label={"Mover "+s.id+" para frente"} onClick={()=>move(s.id,1)}>→</button>
    </div>)}
    <button type="button" onClick={()=>setShortcuts(defaults(items))}>Restaurar padrões</button>
   </div>,settingsTarget)}
 </header>;
}
