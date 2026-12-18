"use strict";
// Unit-test the standalone survey in memory using a recording-free state stub.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const path = require("node:path");
const crypto = require("node:crypto");
const js = fs.readFileSync(path.join(__dirname, "listen.html"), "utf8").split("<script>")[1].split("</script>")[0];
const audio = Object.fromEntries(Array.from({length:48}, (_,i)=>["test"+i,""]));
const nodes = {}, cache = {};
let file;
const env = {crypto, Blob, Math, confirm:()=>true, setTimeout:()=>{},
    URL:{createObjectURL:blob=>{file=blob;return "dummy";}},
    localStorage:{getItem:key=>cache[key],setItem:(k,v)=>cache[k]=v},
    document:{
        getElementById:key=>nodes[key]??={},
        createElement:()=>({click(){}})
    }
};
env.document.getElementById("sound");
Object.assign(nodes.sound,{pause(){},removeAttribute(){},duration:12,played:{length:1,start:()=>0,end:()=>12}});
function load(){
    vm.runInNewContext(js.replace("/* AUDIO */{}", JSON.stringify(audio)),{...env});
}
function answers(){return JSON.parse(Object.values(cache)[0]).answers;}
async function test(){
    load();
    assert.equal(nodes.slider.disabled,true);
    nodes.next.onclick();
    assert.equal(answers().length,0);
    nodes.sound.onended();
    nodes.middle.onclick();
    nodes.next.onclick();
    assert.equal(answers()[0].value,4);
    load();
    assert.equal(answers().length,1);
    nodes.skip.onclick();
    assert.equal(answers()[1].value,null);
    for(let i=2;i<52;i++){
        nodes.sound.onended();
        nodes.slider.value=3.6;
        nodes.slider.oninput();
        nodes.next.onclick();
    }
    assert.equal(nodes.done.hidden,false);
    nodes.save.onclick();
    const exported=JSON.parse(await file.text());
    assert.equal(exported.answers.length,52);
    assert.equal(new Set(exported.answers.map(v=>v.key)).size,48);
    assert.equal(exported.answers[3].value,3.6);
    nodes.fresh.onclick();
    assert.equal(answers().length,0);
    assert.notEqual(exported.session,JSON.parse(Object.values(cache)[0]).session);
    console.log("Offline questionnaire state checks passed");
}
test().catch(error=>{console.error(error);process.exitCode=1;});
