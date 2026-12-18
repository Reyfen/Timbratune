// Exercise the offline report's interaction logic against its generated data, without a browser.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const root = path.join(__dirname, '../obj/weight0411')
const page = fs.readFileSync(path.join(root,'index.html'),'utf8')
const json = page.match(/<script id="study" type="application\/json">([\s\S]+?)<\/script>/)[1]
const script = page.match(/<script>([\s\S]+?)<\/script>/)[1]
const study = JSON.parse(json)
const elements = {}
for (const [,id] of page.matchAll(/\bid="([^"]+)"/g)) {
  assert.ok(!elements[id])
  elements[id] = {}
}
elements.study.textContent = json
elements.trials.value = '0'
elements.view.value = 'raw'
elements.model.value = 'center-and-mic'
vm.runInNewContext(script,{document:{getElementById:id=>elements[id]}},{timeout:2000})
const ui = elements
assert.equal(ui.previous.disabled,true)
assert.equal(ui.description0.hidden,true)
assert.equal(ui.description1.hidden,true)
for (const [j,test] of study.pairs.entries()) {
  assert.equal(Number(ui.trials.value),j)
  assert.equal(ui.show.disabled,false)
  assert.equal(ui.description0.innerHTML,'')
  assert.equal(ui.observed.textContent,'')
  assert.equal(ui.choose1.disabled,false)
  for(const mode of ['raw','controlled','whole']) {
    ui.view.value = mode
    ui.view.onchange()
    for (const [side,voice] of test.sides.entries()) {
      const file = 'blind/'+test.id+'-'+(mode==='whole' ? 'whole-'+voice.side : mode)+'.png'
      assert.equal(ui['image'+side].src,file)
      assert.ok(fs.existsSync(path.join(root,file)))
      assert.equal(ui['graph'+side].className,'chart '+mode+' '+voice.side)
    }
  }
  const answer = test.sides.findIndex(x=>x.light)
  ui['choose'+answer].onclick()
  assert.match(ui.verdict.textContent,/matched/)
  assert.match(ui['choose'+answer].textContent,/Light/)
  for(const [side,x] of test.sides.entries()){
    const description = ui['description'+side]
    assert.equal(description.hidden,false)
    assert.ok(description.innerHTML.includes(x.votes.join(' / ')))
    assert.ok(description.innerHTML.includes(x.p.toFixed(3)))
    assert.ok(description.innerHTML.includes(x.y.toFixed(2)))
  }
  ui.view.value = 'raw'
  ui.view.onchange()
  assert.equal(ui.show.disabled,true)
  ui.next.onclick()
}
assert.equal(ui.next.disabled,true)
assert.match(ui.total.textContent,/15 of 15/)
ui.previous.onclick()
assert.equal(ui.description1.hidden,false)
ui.reset.onclick()
assert.equal(ui.description1.hidden,true)
ui.show.onclick()
assert.match(ui.verdict.textContent,/Revealed/)
assert.match(ui.total.textContent,/No choices/)
ui.trials.value = '1'
ui.trials.onchange()
ui['choose'+study.pairs[1].sides.findIndex(x=>!x.light)].onclick()
assert.match(ui.total.textContent,/0 of 1/)
for(const [name,points] of Object.entries(study.scores)){
  ui.model.value = name
  ui.model.onchange()
  for (const j of [0,1]) {
    const svg = ui['plot'+j].innerHTML
    assert.equal((svg.match(/<circle /g)||[]).length,125)
    assert.equal((svg.match(/#b6491c/g)||[]).length,16)
    assert.doesNotMatch(svg,/undefined|NaN|Infinity/)
    const err = points.reduce((s,p,i)=>s+Math.abs(p[j]-study.y[i]),0)/125
    assert.ok(ui['error'+j].textContent.includes(err.toFixed(3)))
  }
}
console.log('Verified local review choices, image paths, reveal, navigation, reset and all scatterplots.')
