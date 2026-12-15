import {useEffect, useRef, useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {notify} from "./notifications";

export type ScheduledImportReview = {status:"pending"|"unavailable"|"limit_exceeded"}|{status:"ok";scanned:number;structured:number;generic:number;priority_count:number;variant_group_count:number;snapshot_limit:number;reason_counts:Record<string,number>};
export type ReviewSchedule = {available:boolean;active:boolean;interval_seconds:number;network_used:boolean;
  report:null|{status:"unavailable"}|{status:"ok";checked:number;batches?:number;review_due:number;unknown_date:number;metadata_conflicts:number;partial:boolean;generated_at:string;import_review?:ScheduledImportReview}};

export function useKnowledgeSchedule(){
  const [status,setStatus]=useState<ReviewSchedule|null>(null);
  const revision=useRef(0);
  function accept(next:ReviewSchedule|null){revision.current++;setStatus(next);}
  useEffect(()=>{
    let alive=true,busy=false,lastNotice="";
    async function poll(){
      if(!alive||busy||document.hidden)return;
      busy=true;const observed=revision.current;
      try{
        const next=await invoke<ReviewSchedule>("backend_learning",{action:"review-schedule",item:"",payload:{}});
        if(!alive||observed!==revision.current)return;
        setStatus(next);
        const r=next.report;
        if(!next.active){lastNotice="";return;}
        if(!r||r.status!=="ok"||r.partial)return;
        const key=JSON.stringify([r.review_due,r.unknown_date,r.metadata_conflicts,r.partial]);
        if(r.review_due+r.unknown_date+r.metadata_conflicts===0){lastNotice="";return;}
        if(key!==lastNotice){
          lastNotice=key;
          notify("warning","Conhecimento precisa de revisão",
            `No percurso de ${r.checked} registros: ${r.review_due} revisões vencidas, ${r.unknown_date} datas incertas e ${r.metadata_conflicts} inconsistências de metadados.${r.partial?" Consulta parcial.":""} Abra Conhecimento.`,
            {source:"knowledge-review"});
        }
      }catch{if(alive&&observed===revision.current)setStatus(null);}
      finally{busy=false;}
    }
    void poll();
    const timer=window.setInterval(poll,60000);
    document.addEventListener("visibilitychange",poll);
    return()=>{alive=false;window.clearInterval(timer);document.removeEventListener("visibilitychange",poll);};
  },[]);
  return {status,accept};
}
