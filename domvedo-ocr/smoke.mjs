import {chromium,webkit} from "playwright";
import assert from "node:assert/strict";
for (const [name,launcher] of [["chromium",chromium],["webkit",webkit]]) {
 const browser=await launcher.launch({headless:true});
 try {
   const page=await browser.newPage();
   const outside=[];
   await page.route("**/*",route=>{if(!route.request().url().startsWith("http://127.0.0.1:4173/")){outside.push(route.request().url());return route.abort();}return route.continue();});
   page.on("pageerror",e=>console.error(name,e.message));
   await page.goto("http://127.0.0.1:4173/");
   await page.waitForFunction(()=>typeof window.dvPaddleSmoke==="function");
   const text=await page.evaluate(()=>window.dvPaddleSmoke());
   console.log(name,JSON.stringify(text));
   assert(/2577/.test(text),"Expected exact amount");
   assert(/итого|оплату|счет/i.test(text),"Expected Cyrillic");
   assert.equal(outside.length,0,"OCR must not contact external hosts");
 }finally{await browser.close();}
}
