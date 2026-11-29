import {PaddleOCR} from "@paddleocr/paddleocr-js";
import {getDocument,GlobalWorkerOptions} from "pdfjs-dist";
import pdfWorker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
GlobalWorkerOptions.workerSrc=pdfWorker;
const base=new URL(import.meta.env.BASE_URL,location.href);
const asset=p=>new URL(p,base).href;
let enginePromise=null;
function engine(){
  if(!enginePromise) enginePromise=PaddleOCR.create({
    textDetectionModelName:"PP-OCRv5_mobile_det",
    textDetectionModelAsset:{url:asset("models/PP-OCRv5_mobile_det.tar")},
    textRecognitionModelName:"cyrillic_PP-OCRv5_mobile_rec",
    textRecognitionModelAsset:{url:asset("models/cyrillic_PP-OCRv5_mobile_rec.tar")},
    textDetectionBatchSize:1,textRecognitionBatchSize:4,
    ortOptions:{backend:"wasm",wasmPaths:asset("wasm/"),numThreads:1,simd:true}
  }).catch(e=>{enginePromise=null;throw e;});
  return enginePromise;
}
const el=id=>document.getElementById(id);
function rotated(source,degrees){
 const swap=Math.abs(degrees)===90, scale=Math.min(1,2200/Math.max(source.width,source.height));
 const c=document.createElement("canvas");
 c.width=Math.max(1,Math.round((swap?source.height:source.width)*scale));
 c.height=Math.max(1,Math.round((swap?source.width:source.height)*scale));
 const ctx=c.getContext("2d");ctx.fillStyle="white";ctx.fillRect(0,0,c.width,c.height);
 ctx.translate(c.width/2,c.height/2);ctx.rotate(degrees*Math.PI/180);
 ctx.drawImage(source,-source.width*scale/2,-source.height*scale/2,source.width*scale,source.height*scale);
 return c;
}
async function recognizeCanvas(canvas, angle=0){
 const c=rotated(canvas,angle);
 try {
   const ocr=await engine();
   const [r]=await ocr.predict(c,{textDetLimitSideLen:1600,textDetLimitType:"max",textRecScoreThresh:0.35});
   return r.items.map(i=>({text:String(i.text),score:Number(i.score),poly:i.poly}));
 } finally {c.width=c.height=1;}
}
function order(items){
 const rows=[];
 for(const i of items.map(i=>({...i,x:Math.min(...i.poly.map(p=>p[0])),y:i.poly.reduce((s,p)=>s+p[1],0)/i.poly.length,h:Math.max(...i.poly.map(p=>p[1]))-Math.min(...i.poly.map(p=>p[1]))})).sort((a,b)=>a.y-b.y)){
  const r=rows.at(-1);
  if(r&&Math.abs(i.y-r.y)<Math.max(4,Math.min(r.h,i.h)*.5))r.items.push(i);
  else rows.push({y:i.y,h:i.h,items:[i]});
 }
 return rows.map(r=>r.items.sort((a,b)=>a.x-b.x).map(i=>i.text).join("  ")).join("\n");
}
async function readFile(file,angle,progress){
 if(!file||file.size>15*1024*1024)throw Error("Выберите файл до 15 МБ");
 if(file.type==="application/pdf"||/\.pdf$/i.test(file.name)){
  const doc=await getDocument({data:new Uint8Array(await file.arrayBuffer()),isEvalSupported:false,useWasm:false}).promise;
  try{
   if(doc.numPages>10)throw Error("До 10 страниц за один запуск");
   const parts=[];
   for(let p=1;p<=doc.numPages;p++){
    progress("Страница "+p+" из "+doc.numPages);
    const page=await doc.getPage(p),size=page.getViewport({scale:1}),v=page.getViewport({scale:Math.min(3,2200/Math.max(size.width,size.height))});
    const c=document.createElement("canvas");c.width=Math.ceil(v.width);c.height=Math.ceil(v.height);
    try {await page.render({canvasContext:c.getContext("2d"),viewport:v}).promise;parts.push("Страница "+p+"\n"+order(await recognizeCanvas(c,angle)));}
    finally{c.width=c.height=1;page.cleanup();}
   }
   return parts.join("\n\n");
  }finally{await doc.destroy();}
 }
 if(!/^image\/(jpeg|png|webp)$/.test(file.type))throw Error("Поддерживаются PDF, JPG, PNG, WebP");
 const image=await createImageBitmap(file);
 try{return order(await recognizeCanvas(image,angle));}finally{image.close();}
}
el("run").onclick=async()=>{
 el("run").disabled=true;el("save").disabled=true;el("result").value="";
 try{
  el("status").textContent="Загружаем локальную модель…";
  const file=el("file").files[0];
  const result=await readFile(file,Number(el("angle").value),s=>el("status").textContent=s);
  el("result").value=result;
  el("save").disabled=!result;
  el("status").textContent="Готово. Сверьте результат с оригиналом.";
 }catch(e){el("status").textContent="Не удалось распознать: "+e.message;}
 finally{el("run").disabled=false;}
};
el("save").onclick=()=>{const url=URL.createObjectURL(new Blob([el("result").value],{type:"text/plain;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="domvedo-ocr.txt";a.click();URL.revokeObjectURL(url);};
// Synthetic smoke tests use this interface only; no document storage or network upload.
window.dvPaddleSmoke=async()=>{const c=document.createElement("canvas");c.width=850;c.height=230;const ctx=c.getContext("2d");ctx.fillStyle="white";ctx.fillRect(0,0,c.width,c.height);ctx.fillStyle="black";ctx.font="36px Arial";ctx.fillText("Счет на оплату",30,70);ctx.fillText("Итого 2577,00 руб.",30,145);return order(await recognizeCanvas(c));};

// Optional bridge: only an explicit launch from the production cabinet can
// transfer a file via the browser. No fetch, form submission or file storage.
const parentOrigin="https://domvedo.ru";
if(new URLSearchParams(location.search).get("domvedo")==="1" && window.opener){
 const opener=window.opener;
 let session=null;
 const send=document.createElement("button");
 send.textContent="Передать текст в ДомВедО";send.disabled=true;el("save").after(send);
 const refresh=async()=>{
  if(!session)return;
  el("run").disabled=true;send.disabled=true;el("save").disabled=true;el("result").value="";
  try{
   el("status").textContent="Загружаем локальную модель…";
   const value=await readFile(session.file,Number(el("angle").value),s=>el("status").textContent=s);
   el("result").value=value;send.disabled=!value;el("save").disabled=!value;
   el("status").textContent="Сверьте текст с оригиналом и передайте его в кабинет.";
  }catch(e){el("status").textContent="Ошибка распознавания: "+e.message;}
  finally{el("run").disabled=false;}
 };
 window.addEventListener("message",e=>{
  if(e.origin!==parentOrigin || e.source!==opener || session || !e.data ||
     e.data.type!=="dv-ocr-request" || typeof e.data.token!=="string" ||
     !/^[a-f0-9]{32}$/.test(e.data.token) || !(e.data.file instanceof Blob) ||
     e.data.file.size>15*1024*1024)return;
  session={file:e.data.file,token:e.data.token};
  el("file").disabled=true;
  el("run").onclick=refresh;
  refresh();
 });
 send.onclick=()=>{
  if(!session || !el("result").value)return;
  opener.postMessage({type:"dv-ocr-result",token:session.token,text:el("result").value.slice(0,200000)},parentOrigin);
  send.disabled=true;el("status").textContent="Текст передан в кабинет. Проверьте позиции.";
 };
 opener.postMessage({type:"dv-ocr-ready"},parentOrigin);
}

// Automatic fallback runs in an isolated frame; the scan stays in browser memory.
if (new URLSearchParams(location.search).get("auto")==="1" && window.parent!==window) {
 const cabinet=window.parent;
 let busy=false;
 window.addEventListener("message",async e=>{
  if(e.origin!==parentOrigin || e.source!==cabinet || busy || !e.data ||
     e.data.type!=="dv-ocr-request" || !/^[a-f0-9]{32}$/.test(e.data.token||"") ||
     !(e.data.file instanceof Blob) || !e.data.file.size || e.data.file.size>15*1024*1024)return;
  busy=true;
  const token=e.data.token;
  try {
   // Prefer the orientation with the most plausible Cyrillic text; at most 3 passes.
   let best="",bestScore=-1;
   for (const angle of [0,90,-90]) {
    const value=await readFile(e.data.file,angle,()=>{});
    const score=(value.match(/[а-яё]{3,}/gi)||[]).reduce((n,w)=>n+Math.min(w.length,18),0);
    if(score>bestScore){best=value;bestScore=score;}
    if(angle===0 && score>=45 && /(?:итог|всего|наименован|количество|сч[её]т)/i.test(value))break;
   }
   cabinet.postMessage({type:"dv-ocr-result",token,text:best.slice(0,200000)},parentOrigin);
  } catch(e) {
   cabinet.postMessage({type:"dv-ocr-error",token,message:String(e.message||"Ошибка OCR").slice(0,200)},parentOrigin);
  } finally {busy=false;}
 });
 cabinet.postMessage({type:"dv-ocr-ready"},parentOrigin);
}
