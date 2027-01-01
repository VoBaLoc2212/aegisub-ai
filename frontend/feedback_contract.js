/* Offline canonical JSON helpers for feedback v1. No network or storage. */
(function(root){
  "use strict";
  const MAX_RECORD_BYTES=131072;
  function validString(value){
    if(Array.from(value).length>MAX_RECORD_BYTES)throw TypeError("Invalid canonical string");
    for(let i=0;i<value.length;i++){
      const c=value.charCodeAt(i);
      if(c>=0xD800&&c<=0xDBFF){
        const d=value.charCodeAt(++i);
        if(!(d>=0xDC00&&d<=0xDFFF))throw TypeError("Invalid canonical string");
      }else if(c>=0xDC00&&c<=0xDFFF)throw TypeError("Invalid canonical string");
    }
  }
  function canonicalJson(value,depth=0){
    if(depth>64)throw TypeError("Canonical JSON depth exceeded");
    if(value===null||typeof value==="boolean")return JSON.stringify(value);
    if(typeof value==="number"){
      if(!Number.isSafeInteger(value))throw TypeError("Canonical JSON requires safe integers");
      return JSON.stringify(value);
    }
    if(typeof value==="string"){validString(value);return JSON.stringify(value)}
    if(Array.isArray(value)){
      const children=[];
      for(let i=0;i<value.length;i++){
        if(!Object.prototype.hasOwnProperty.call(value,i))throw TypeError("Sparse array");
        children.push(canonicalJson(value[i],depth+1));
      }
      return "["+children.join(",")+"]";
    }
    if(typeof value==="object"&&value!==null&&
      (Object.getPrototypeOf(value)===Object.prototype||Object.getPrototypeOf(value)===null)){
      const keys=Object.keys(value).sort();
      if(Object.getOwnPropertySymbols(value).length||keys.length!==Object.getOwnPropertyNames(value).length)
        throw TypeError("Canonical JSON requires plain JSON properties");
      return "{"+keys.map(k=>{
        if(!/^[\x00-\x7f]*$/.test(k))throw TypeError("Canonical JSON requires ASCII keys");
        return JSON.stringify(k)+":"+canonicalJson(value[k],depth+1);
      }).join(",")+"}";
    }
    throw TypeError("Invalid canonical JSON value");
  }
  async function canonicalDigest(value,subtle=root.crypto?.subtle){
    if(!subtle)throw Error("Web Crypto unavailable");
    const digest=await subtle.digest("SHA-256",new TextEncoder().encode(canonicalJson(value)));
    return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
  }
  const api=Object.freeze({canonicalJson,canonicalDigest});
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.StudioFeedbackContract=api;
})(globalThis);
