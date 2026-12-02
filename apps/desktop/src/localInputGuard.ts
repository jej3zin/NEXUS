import {invoke} from "@tauri-apps/api/core";

export type LocalInputAction="voice.capture"|"voice.speak"|"screen.capture"|"folder.select"|"camera.preview"|"sensor.environment.read";
export type InputObservation={allowed:boolean;epoch:number;instance:string};

export async function authorizeInput(action:LocalInputAction):Promise<InputObservation>{
 const observation=await invoke<InputObservation>("guardian_check_local_input",{action});
 if(observation?.allowed!==true||!Number.isSafeInteger(observation.epoch)||observation.epoch<0||typeof observation.instance!=="string"||! /^[a-f0-9]{32}$/.test(observation.instance))throw Error("Guardian indisponível.");
 return observation;
}

export async function verifyInput(action:LocalInputAction,prior:InputObservation):Promise<boolean>{
 try{return await invoke<boolean>("guardian_verify_local_input",{action,prior})===true;}catch{return false;}
}

// One outstanding request, no overlapping polls; revoke on denial or transport error.
// The observation is not a capability and never authorizes a new operation.
export function watchInput(action:LocalInputAction,prior:InputObservation,onRevoked:()=>void){
 let active=true;
 let timer:number|undefined;
 const stop=()=>{active=false;if(timer!==undefined)window.clearTimeout(timer);};
 const tick=async()=>{
  if(!active)return;
  const valid=await verifyInput(action,prior);
  if(!active)return;
  if(!valid){stop();onRevoked();return;}
  timer=window.setTimeout(()=>void tick(),500);
 };
 timer=window.setTimeout(()=>void tick(),500);
 return stop;
}
