import {mkdirSync, readdirSync, copyFileSync} from "node:fs";
mkdirSync("public/wasm",{recursive:true});
for (const name of readdirSync("node_modules/onnxruntime-web/dist")) {
  if (/^ort-wasm.*\.(wasm|mjs)$/.test(name))
    copyFileSync("node_modules/onnxruntime-web/dist/"+name,"public/wasm/"+name);
}
