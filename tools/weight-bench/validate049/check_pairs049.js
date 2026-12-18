// Check the generated, local pair explorer without starting a browser or accessing audio.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const page = fs.readFileSync(path.join(__dirname, '../obj/validation049/disagreements/index.html'), 'utf8')
const rows = Array.from(page.matchAll(/<tr data-tags="([^"]+)"><td>([^<]+)<\/td>/g),
    ([, tags, textContent]) => ({ dataset: { tags }, cells: [{ textContent }] }))
const fields = { group: { value: 'all' }, query: { value: '' }, n: {} }
const document = {
    getElementById: id => fields[id],
    querySelectorAll: selector => {
        assert.equal(selector, '#cases tbody tr')
        return rows
    }
}
const scripts = Array.from(page.matchAll(/<script>([\s\S]+?)<\/script>/g))
assert.equal(scripts.length, 1)
vm.runInNewContext(scripts[0][1], { document }, { timeout: 1000 })
assert.equal(fields.n.textContent, '94 shown')
for (const [value, expected] of Object.entries({
    opposed: 28, near: 54, aligned: 12, lost: 44, repeat: 47, priority: 5, rescued: 9, all: 94
})) {
    fields.group.value = value
    fields.group.onchange()
    assert.equal(rows.filter(row => !row.hidden).length, expected)
}
fields.query.value = ' P364 '
fields.query.oninput()
assert.equal(fields.n.textContent, '16 shown')
fields.group.value = 'opposed'
fields.group.onchange()
assert.equal(fields.n.textContent, '9 shown')
assert.equal(page.match(/<audio controls preload="none"/g).length, 40)
assert.ok(!page.includes('autoplay'))
assert.ok(!page.includes('NaN'))
console.log('All 94 cases, combined filters and manual audio controls verified.')
