"use strict";
// The browser adapter owns persistence, HTTP transport and file delivery.
// A packaged host can supply these same capabilities without changing the views.
function makeHost({transport=fetch, deliver} = {}) {
  const mappingsKey = "drl.mappings.v1";
  let shared = null;
  function configure(config) {
    shared = config.mappings ?? null;
  }
  async function request(path, body) {
    if (!/^[a-z0-9/-]+(?:\?[^#]*)?$/.test(path)) throw Error("Geçersiz API yolu.");
    const binary = body instanceof Blob;
    const opts = body === undefined ? {} : {
      method: "POST", headers: {"Content-Type": binary ? "application/octet-stream" : "application/json"},
      body: binary ? body : JSON.stringify(body)
    };
    const response = await transport("/api/" + path, {...opts, mode:"same-origin", redirect:"error"});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "İstek tamamlanamadı.");
    return result;
  }

  async function stream(path, body, signal, accept) {
    if(path!=="ai/chat")throw Error("connection");
    const response=await transport("/api/"+path,{method:"POST",mode:"same-origin",redirect:"error",
      headers:{"Content-Type":"application/json"},body:JSON.stringify(body),signal});
    if(!response.ok)throw Error((await response.json()).error);
    const reader=response.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest="",ended=false;
    try {
      while(true){
        const {value,done}=await reader.read();
        if(done)break;
        const rows=(rest+value).split("\n");
        rest=rows.pop();
        for(const row of rows){
          if(!row)continue;
          const msg=JSON.parse(row);
          if(msg.event==="done")ended=true;
          accept(msg);
          if(msg.event==="stream"){await Promise.resolve();signal.throwIfAborted();}
        }
      }
      if(!ended)throw Error("incomplete");
    }finally{await reader.cancel().catch(()=>{});}
  }

  function readMappings() {
    if (shared !== null) return shared;
    try {
      const saved = JSON.parse(localStorage.getItem(mappingsKey) || "[]");
      return Array.isArray(saved) ? saved : [];
    } catch { return []; }
  }

  async function writeMappings(settings) {
    try {
      if (shared !== null) {
        shared = (await request("mappings", settings.at(-1))).mappings;
        return true;
      }
      localStorage.setItem(mappingsKey, JSON.stringify(settings));
      return true;
    } catch { return false; }
  }

  function download(name, data, path) {
    if (deliver) return deliver(name, data);
    const link = document.createElement("a");
    const url = path || URL.createObjectURL(new Blob([JSON.stringify(data,null,2)], {type:"application/json"}));
    link.href = url;
    link.download = name;
    try { link.click(); }
    finally { if (!path) setTimeout(() => URL.revokeObjectURL(url), 1000); }
  }
  function exportDecision(record) {
    download("decision-" + record.id.slice(0,12) + ".json", record,
      record.saved_utc ? "/api/decisions/" + record.id + "/export" : null);
  }
  function exportFile(name,content,type) {
    if(deliver)return deliver(name,content,type);
    const url=URL.createObjectURL(new Blob([content],{type}));
    try{download(name,null,url);}finally{setTimeout(()=>URL.revokeObjectURL(url),10000);}
  }
  return Object.freeze({exportFile,request, stream, configure, readMappings, writeMappings, exportDecision,
    exportReport:report=>download("analysis-"+report.record.slice(0,12)+".json",report),
    exportMappings:()=>download("mappings.json",readMappings())});
}
const host = makeHost();
const api = host.request;
