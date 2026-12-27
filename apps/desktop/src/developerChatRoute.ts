/** UI-only routing. A suggestion or explicit command never grants execution authority. */
export type DeveloperChatRoute = {kind:"explicit"|"suggested";source:string};

export function developerChatRoute(message:string):DeveloperChatRoute|null {
 const explicit=/^[ \t]*(?:\/developer(?=[ \t\r\n]|$)|developer[ \t]*:)[ \t]*/i.exec(message);
 if(explicit)return {kind:"explicit",source:message.slice(explicit[0].length)};
 // Conservative suggestions only; ordinary messages are still sent to Chat.
 if(message.length>16000||/[\r\n?]/.test(message))return null;
 const intent=/^[ \t]*(?:corrija|implemente|refatore|teste|depure|conserte|modifique|adicione)\s+/i.test(message);
 const target=/\b(?:código|software|função|arquivo|teste[s]?|bug|backend|frontend|repositório|projeto|nexus|outbreak zones)\b/iu.test(message);
 return intent&&target?{kind:"suggested",source:message}:null;
}

export function developerChatBlock(route:DeveloperChatRoute,context:{
 busy:boolean;reviewOpen:boolean;attachments:number;memory:boolean;embedding:boolean;
}):string {
 if(context.busy)return "Conclua a operação atual.";
 if(context.reviewOpen)return "Conclua ou feche a revisão Developer atual.";
 if(context.attachments||context.memory||context.embedding)
  return "Remova os anexos e desative memória e embeddings antes de encaminhar ao Developer.";
 if(!route.source.trim()||route.source.length>16000)
  return "Informe uma tarefa Developer de até 16.000 caracteres.";
 return "";
}
