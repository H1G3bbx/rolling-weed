// Lightweight, immutable meshes for photographed specimens. Rendered
// only in close-up; the desk uses its existing Canvas 2D draw loop.
const kkModelAssets=new Map([
 ['Khalifa Kush','kush'],['Khalifa Mints','mints'],['Violet Sky','violet'],['Baby Turtle','baby'],['Point Breeze','point-breeze']
].map(([name,slug])=>[name,{path:'./assets/kk-'+slug,frame:{"kush":[1.0037794,-0.0038721,0.0008750,0.5015162],"mints":[1.0050535,-0.0109636,0.0089153,0.5015476],"violet":[0.9452396,0.0690505,0.0236669,0.5440449],"baby":[0.9761647,-0.0036913,-0.0241018,0.5083461],"point-breeze":[0.9837757,-0.0042652,0.0022476,0.4988296]}[slug],inferredDetail:slug==='point-breeze'?1:['mints', 'violet', 'baby'].includes(slug)?2:0,mesh:null,loading:null,image:null}]));
// Optional original vertex-colored game props. No mandatory install dependency.
const optionalSpecs=[["9 Pound Hammer","9-pound-hammer",[2.0159200808989857,2.145989835903576,0,5.236690281111464],true],["Blue Dream","blue-dream",[1.2541893516892881,2.08,0,5.080515445719329],true],["Alien Cookies","alien-cookies",[1.4933211428571431,2.08,0,5.489861990147784],true],["Blueberry Cookies","blueberry-cookies",[2.009557534344696,2.0800323676531596,0,5.606052183581916],true],["Bubba Kush","bubba-kush",[1.519186518003235,2.0799819823786887,0,5.39421180730041],true],["Bubble Gum","bubble-gum",[1.4108246611616766,2.08,0,5.1880717188292],true],["Charlotte’s Web","charlottes-web",[1.491264367816092,2.08,0,5.089239598278336],true],["Chemdawg","chemdawg",[2.102172307736264,1.2159981223248966,0,5.320764967977346],true],["Cherry Diesel","cherry-diesel",[1.5294338182280842,2.08,0,5.02762189765248],true],["Pineapple Express","pineapple-express",[1.2539319222885856,2.1074486088883795,0,5.011575332266422],true]];
const proportionGeometryRev=new Set(["blueberry-cookies","bubba-kush"]);const proportionAtlasTurns=new Set([]);
for(const [name,slug,frame,fitWide] of optionalSpecs)kkModelAssets.set(name,{optional:true,path:'./assets/specimens/v02/kk-'+slug,inferredDetail:-1,frame:[frame[0],frame[1],1,frame[3]||0],fitWide,atlasTurn:proportionAtlasTurns.has(slug)?1:0,geometryRev:proportionGeometryRev.has(slug)?'upright1':'',spriteRev:'uv3upright1',mesh:null,loading:null,image:null,retryAt:0});
function parseKKMesh(buffer,fitWide=false){
 const d=new DataView(buffer);
 if(d.byteLength<12||d.getUint32(0)!==0x52574231)throw Error('Invalid specimen asset');
 const n=d.getUint32(4,true),m=d.getUint32(8,true);
 const baseBytes=12+9*n+6*m,uvStart=baseBytes+16384,hasUV=fitWide&&d.byteLength===uvStart+4+12*m&&d.getUint32(uvStart)===0x52555631;
 const privateCap=fitWide&&(d.byteLength===uvStart||hasUV);
 if(n<3||n>65535||!m||m>150000||(!privateCap&&d.byteLength!==baseBytes))throw Error('Invalid specimen geometry');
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
 const h=maxY-minY,scale=2.08/(fitWide?Math.max(h,maxX-minX,maxZ-minZ):h);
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
 let cornerUv=null;
 if(hasUV){cornerUv=new Float32Array(m*6);for(let i=0;i<cornerUv.length;i++)cornerUv[i]=d.getUint16(uvStart+4+i*2,true)/65535;}
 return {vertices:v,indices:idx,capData:privateCap?new Uint8Array(buffer,baseBytes,16384):null,cornerUv};
}
function needsKKAsset(name){
 const a=kkModelAssets.get(name);
 return !!(a&&(!a.mesh||(a.optional&&!a.mesh.surface&&!(a.surfaceRetryAt>Date.now()))));
}
function missingKKAsset(name){
 const a=kkModelAssets.get(name);
 return !!(a&&(!a.mesh||(a.optional&&!a.mesh.surface)));
}
function loadKKSurface(a){
 return new Promise(resolve=>{
  const image=new Image();image.decoding='async';
  image.onload=()=>resolve(image);image.onerror=()=>resolve(null);
  image.src=a.path+(a.optional?'-detail.webp':'-surface.webp');
 });
}
function requestKKMesh(name){
 const a=kkModelAssets.get(name);
 if(!a)return Promise.resolve(null);
 if(a.mesh){
  if(!a.optional||a.mesh.surface||a.surfaceRetryAt>Date.now())return Promise.resolve(a.mesh);
  // A geometry-only success remains usable while failed optional texture retries.
  if(!a.loading)a.loading=loadKKSurface(a).then(at=>{
   if(at){a.mesh.surface=at;a.surfaceRevision=(a.surfaceRevision||0)+1}
   else a.surfaceRetryAt=Date.now()+15000;
   return a.mesh
  }).finally(()=>a.loading=null);
  return a.loading
 }
 if(a.optional&&a.retryAt>Date.now())return Promise.resolve(null);
 if(!a.loading){
  const surface=loadKKSurface(a);
  const geometry=fetch(a.path+'.bin'+(a.geometryRev?'?v='+a.geometryRev:'')).then(r=>{
   if(!r.ok)throw Error('Model unavailable');
   return r.arrayBuffer();
  }).then(buf=>parseKKMesh(buf,a.fitWide));
  a.loading=Promise.all([geometry,surface]).then(([mesh,at])=>{
   mesh.surface=at;mesh.frame=a.frame;mesh.inferredDetail=a.inferredDetail;if(a.optional&&!at)a.surfaceRetryAt=Date.now()+15000;return a.mesh=mesh;
  }).catch(()=>{if(a.optional)a.retryAt=Date.now()+15000;return null}).finally(()=>a.loading=null);
 }
 return a.loading;
}
function watchKKAsset(name,active,refresh){
 // Open viewers retry a failed optional asset at most twice: after the 15s cool-down, or at once when the network returns.
 let tries=0,timer=0;
 const stop=()=>{clearTimeout(timer);removeEventListener('online',onOnline)};
 const run=force=>{
  clearTimeout(timer);
  if(!active()||!missingKKAsset(name)){stop();return}
  const a=kkModelAssets.get(name);
  if(force){a.retryAt=0;a.surfaceRetryAt=0}
  requestKKMesh(name).then(asset=>{
   if(!active()){stop();return}
   if(asset)refresh(asset);
   if(!missingKKAsset(name)||++tries>=2){stop();return}
   timer=setTimeout(()=>run(false),15500)
  })
 };
 const onOnline=()=>{if(tries<2){tries++;run(true)}};
 addEventListener('online',onOnline);
 // Callers may run before showModal(); check active() on the next tick so a cold first open still fetches.
 timer=setTimeout(()=>run(false),0)
}
function tabletopKK(name,redraw){
 const a=kkModelAssets.get(name);
 if(!a)return null;
 if(!a.image){
  if(a.optional&&a.imageRetryAt>Date.now())return null;
  a.image=new Image();a.image.onload=redraw;if(a.optional)a.image.onerror=()=>{a.imageRetryAt=Date.now()+15000;a.image=null};a.image.src=a.path+'.webp'+(a.spriteRev?'?v='+a.spriteRev:'');
 }
 return a.image.complete&&a.image.naturalWidth?a.image:null;
}
