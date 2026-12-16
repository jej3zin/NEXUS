/** Bind explicit transport selection and availability to the exact chat files. */
export type UploadSelection = {session:string;items:readonly {kind:string;file:Blob}[]};
export type UploadAvailability = {selection:UploadSelection;available:boolean};
export function snapshotUploadSelection(session:string,items:UploadSelection['items']):UploadSelection {
 return {session,items:items.map(({kind,file})=>({kind,file}))};
}
export function matchesUploadSelection(selection:UploadSelection|null,session:string,items:UploadSelection['items']):boolean {
 return !!selection&&selection.session===session&&selection.items.length===items.length&&selection.items.every((item,i)=>item.kind===items[i].kind&&item.file===items[i].file);
}
export function availabilityFor(observation:UploadAvailability|null,session:string,items:UploadSelection['items']):boolean|null {
 return observation&&matchesUploadSelection(observation.selection,session,items)?observation.available:null;
}
export function uploadSendAllowed(selection:UploadSelection|null,observation:UploadAvailability|null,session:string,items:UploadSelection['items']):boolean {
 return selection===null||(items.length>0&&matchesUploadSelection(selection,session,items)&&availabilityFor(observation,session,items)===true);
}
