export type GraphNode={id:string;excerpt:string;source?:string;reviewed_origin?:boolean;created_at?:string;pinned?:boolean;uses?:number};
export type GraphEdge={left:string;right:string;kind:"registered"|"topic";reason:string};
export type GraphPoint={x:number;y:number;radius:number};
export function provenance(source?:string, reviewed=false){
 if(source==="user")return "Usuário";
 if(source?.startsWith("learning:"))return reviewed ? "Aprendizado aprovado" : "Origem de aprendizado declarada";
 if(source==="nexus")return "Origem NEXUS declarada";
 return "Origem não classificada";
}
export function buildLayout(nodes:readonly GraphNode[],edges:readonly GraphEdge[]){
 // Bounded deterministic layout: actual links attract, all nodes repel.
 const width=680,height=500,n=nodes.length;
 const points=new Map<string,GraphPoint>();
 const degree=new Map<string,number>();
 for(const e of edges){if(e.left===e.right)continue;degree.set(e.left,(degree.get(e.left)??0)+1);degree.set(e.right,(degree.get(e.right)??0)+1);}
 nodes.forEach((node,i)=>{
  const angle=i*2.3999632297,rad=30+Math.sqrt(i)*33;
  const relevance=Math.min(8,Math.log2(1+Math.max(0,node.uses??0))+Math.log2(1+(degree.get(node.id)??0))+(node.pinned?2:0));
  points.set(node.id,{x:width/2+rad*Math.cos(angle),y:height/2+rad*Math.sin(angle),radius:8+relevance});
 });
 const valid=edges.filter(e=>points.has(e.left)&&points.has(e.right)&&e.left!==e.right);
 const ordered=[...points.values()];
 for(let step=0;step<100;step++){
  const forces=ordered.map(()=>({x:0,y:0}));
  const index=new Map(nodes.map((node,i)=>[node.id,i]));
  for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
   const a=ordered[i],b=ordered[j];const dx=b.x-a.x,dy=b.y-a.y,d=Math.max(1,Math.hypot(dx,dy));
   const strength=Math.min(14,2300/(d*d)),fx=dx/d*strength,fy=dy/d*strength;
   forces[i].x-=fx;forces[i].y-=fy;forces[j].x+=fx;forces[j].y+=fy;
  }
  for(const edge of valid){
   const i=index.get(edge.left)!,j=index.get(edge.right)!;
   const a=ordered[i],b=ordered[j],dx=b.x-a.x,dy=b.y-a.y,d=Math.max(1,Math.hypot(dx,dy));
   const target=edge.kind==="registered"?58:96,force=(d-target)*.018;
   forces[i].x+=dx/d*force;forces[i].y+=dy/d*force;forces[j].x-=dx/d*force;forces[j].y-=dy/d*force;
  }
  const cooling=1-step/125;
  ordered.forEach((p,i)=>{p.x=Math.max(30,Math.min(width-30,p.x+(forces[i].x+(width/2-p.x)*.004)*cooling));p.y=Math.max(30,Math.min(height-30,p.y+(forces[i].y+(height/2-p.y)*.004)*cooling));});
 }
 return {points,width,height};
}
