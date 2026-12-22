// Lightweight, immutable meshes for photographed specimens. Rendered
// only in close-up; the desk uses its existing Canvas 2D draw loop.
const kkModelAssets=new Map([
 ['Khalifa Kush','kush'],['Khalifa Mints','mints'],['Violet Sky','violet'],['Baby Turtle','baby'],['Point Breeze','point-breeze']
].map(([name,slug])=>[name,{path:'./assets/kk-'+slug,frame:{"kush":[1.0037794,-0.0038721,0.0008750,0.5015162],"mints":[1.0050535,-0.0109636,0.0089153,0.5015476],"violet":[0.9452396,0.0690505,0.0236669,0.5440449],"baby":[0.9761647,-0.0036913,-0.0241018,0.5083461],"point-breeze":[0.9837757,-0.0042652,0.0022476,0.4988296]}[slug],inferredDetail:slug==='point-breeze'?1:['mints', 'violet', 'baby'].includes(slug)?2:0,mesh:null,loading:null,image:null}]));
function parseKKMesh(buffer){
 const d=new DataView(buffer);
 if(d.byteLength<12||d.getUint32(0)!==0x52574231)throw Error('Invalid specimen asset');
 const n=d.getUint32(4,true),m=d.getUint32(8,true);
 if(n<3||n>65535||!m||m>150000||d.byteLength!==12+9*n+6*m)throw Error('Invalid specimen geometry');
 const v=new Float32Array(n*10),idx=new Uint16Array(m*3);
 let minX=Infinity,minY=Infinity,minZ=Infinity,maxX=-Infinity,maxY=-Infinity,maxZ=-Infinity;
 for(let i=0;i<n;i++){
  const a=12+i*9,b=i*10;
  const x=d.getInt16(a,true)/30000,y=d.getInt16(a+4,true)/30000,z=-d.getInt16(a+2,true)/30000;
  v[b]=x;v[b+1]=y;v[b+2]=z;
  minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y);minZ=Math.min(minZ,z);maxZ=Math.max(maxZ,z);
  for(let j=0;j<3;j++)v[b+6+j]=d.getUint8(a+6+j)/255;
  v[b+9]=3;
 }
 const h=maxY-minY,scale=2.08/h;
 if(!(h>.05))throw Error('Empty specimen');
 for(let i=0;i<n*10;i+=10){
  v[i]=(v[i]-(minX+maxX)/2)*scale;
  v[i+1]=(v[i+1]-(minY+maxY)/2)*scale;
  v[i+2]=(v[i+2]-(minZ+maxZ)/2)*scale;
 }
 for(let i=0;i<idx.length;i++){
  const j=d.getUint16(12+9*n+2*i,true);
  if(j>=n)throw Error('Bad specimen index');
  idx[i]=j;
 }
 for(let i=0;i<idx.length;i+=3){
  const a=idx[i]*10,b=idx[i+1]*10,c=idx[i+2]*10;
  const x=v[b]-v[a],y=v[b+1]-v[a+1],z=v[b+2]-v[a+2],u=v[c]-v[a],w=v[c+1]-v[a+1],t=v[c+2]-v[a+2];
  const nx=y*t-z*w,ny=z*u-x*t,nz=x*w-y*u;
  for(let j=i;j<i+3;j++){
   const k=idx[j]*10+3;v[k]+=nx;v[k+1]+=ny;v[k+2]+=nz;
  }
 }
 // Close-ups are lit but not re-colored by the procedural frost shader.
 for(let i=3;i<v.length;i+=10){
  const x=v[i],y=v[i+1],z=v[i+2],f=Math.hypot(x,y,z)||1;
  v[i]=x/f;v[i+1]=y/f;v[i+2]=z/f;
 }
 return {vertices:v,indices:idx};
}
function requestKKMesh(name){
 const a=kkModelAssets.get(name);
 if(!a)return Promise.resolve(null);
 if(a.mesh)return Promise.resolve(a.mesh);
 if(!a.loading){
  const surface=new Promise(resolve=>{
   const image=new Image();image.decoding='async';
   image.onload=()=>resolve(image);image.onerror=()=>resolve(null);
   image.src=a.path+'-surface.webp';
  });
  const geometry=fetch(a.path+'.bin').then(r=>{
   if(!r.ok)throw Error('Model unavailable');
   return r.arrayBuffer();
  }).then(parseKKMesh);
  a.loading=Promise.all([geometry,surface]).then(([mesh,at])=>{
   mesh.surface=at;mesh.frame=a.frame;mesh.inferredDetail=a.inferredDetail;return a.mesh=mesh;
  }).catch(()=>null).finally(()=>a.loading=null);
 }
 return a.loading;
}
function tabletopKK(name,redraw){
 const a=kkModelAssets.get(name);
 if(!a)return null;
 if(!a.image){
  a.image=new Image();a.image.onload=redraw;a.image.src=a.path+'.webp';
 }
 return a.image.complete&&a.image.naturalWidth?a.image:null;
}
