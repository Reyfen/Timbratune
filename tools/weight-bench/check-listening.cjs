// Smoke-test the generated study without a browser or access to audio devices.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const vm = require("node:vm");
class Element {
    children = [];
    classList = {add() {}, remove() {}};
    append(x) { this.children.push(x); }
    replaceChildren() { this.children = []; }
    setAttribute() {}
    click() {}
}
const cross = process.argv.includes("--crossover");
const html = fs.readFileSync(path.join(__dirname, "obj", cross ? "crossover.html" : "listen.html"), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const study = new vm.Script(script + `
    assert.equal(Object.keys(data.audio).length, data.cross ? 44 : 32);
    for (const x of Object.values(data.audio))
        assert.equal(Buffer.from(x,"base64").length, 96044);
    assert.equal(new Set(order.map(x => x.i)).size,data.cross ? 22 : 16);
    for (const [pos, step] of order.entries()) {
        assert(el("next").disabled);
        if (step.repeat) {
            const first = order.findIndex(x=>x.i===step.i);
            assert(first+5<=pos && step.flip!==order[first].flip);
        }
        el("a").onclick();
        const q = el("questions").children;
        q[0].children[0].children[step.flip ? 2 : 0].onclick();
        q[1].children[0].children[1].onclick();
        if (data.cross) {
            q[2].children[0].children[step.flip ? 0 : 2].onclick();
            q[3].children[0].children[1].onclick();
        }
        assert(el("next").disabled);
        el("b").onclick();
        assert(!el("next").disabled);
        el("next").onclick();
    }
    assert(el("results").innerHTML.includes(data.cross ? "Thank you" : "same weight answer on 2"));
    assert.equal(answers.length,data.cross ? 24 : 18);
    if(data.cross) assert(answers.every(x => x.pitch===-1 && x.size===0));
    assert(answers.every(x => x.weight===1 && x.breath===0));
    el("save").onclick();
    const exported = JSON.parse(readExport());
    assert.equal(exported.answers.length, order.length);
    assert.equal(exported.study, data.id);
    assert.equal(exported.audio, undefined);
    if(data.cross) assert.equal(exported.trials, undefined);
`);
for (let i=0; i<10; i++) {
    const nodes = {};
    let saved;
    study.runInNewContext({
        assert, Buffer,
        readExport: () => saved,
        Blob: class { constructor(chunks) { saved = chunks.join(""); } },
        URL: {createObjectURL: () => "mock", revokeObjectURL() {}},
        setTimeout: fn => fn(),
        document: {getElementById(id) { return nodes[id] ??= new Element(); }, createElement() { return new Element(); }},
        Audio: class { pause() {} play() { this.onended(); return Promise.resolve(); } }
    }, {timeout:3000});
}
console.log("Passed 10 randomized listening sessions with simulated playback.");
