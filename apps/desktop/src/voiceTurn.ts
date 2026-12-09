import type {ChatRoute} from "./ModelRouterPanel";

export type VoiceTurn={text:string;session:string;model:string;routing:ChatRoute|null};
type VoiceContext={visible:boolean;session:string;model:string;routing:ChatRoute|null;busy:boolean;draft:string;attachments:number;useMemory:boolean;synthesis:boolean};

// The explicit authorization covers only this recognized utterance in the
// original chat/model context, never old draft text or unrelated attachments.
export function voiceTurnAllowed(turn:VoiceTurn,context:VoiceContext):boolean{
 return !!turn.text.trim()&&turn.text.length<=4000&&context.visible&&
   context.session===turn.session&&!!context.model&&context.model===turn.model&&
   context.routing===turn.routing&&!context.busy&&!context.draft.trim()&&
   context.attachments===0&&!context.useMemory&&context.synthesis;
}
