// The original blind choices remain immutable. The review reorders the two display panels.
const byId = id => document.getElementById(id)
const data = JSON.parse(byId('study').textContent)
const answers = new Map()
const seen = new Set()
const select = byId('trials')
const view = byId('view')
const sideLabel = position => position === 0 ? 'Left' : 'Right'
const pct = n => (100*n).toFixed(0)+'%'
const signed = (n,k=2) => (n>0 ? '+' : '')+n.toFixed(k)

function renderTrial() {
  const pos = Number(select.value)
  const trial = data.pairs[pos]
  const mode = view.value
  const answer = answers.get(pos)
  const shown = seen.has(pos)
  const correct = trial.sides.findIndex(x=>x.light)
  const feedback = shown ? (answer === undefined ? 'Revealed' : answer===correct ? 'You matched the listeners' : 'Listeners chose the other voice') : ''
  byId('detail').textContent = trial.type+'  ·  Pair '+(pos+1)+' of '+data.pairs.length
  byId('caption').textContent = ({
    raw:'Blind review excerpt, up to 2.4 s. Brighter bands show stronger energy relative to this excerpt’s peak.',
    controlled:'The upper plot uses 160 Hz pitch for the same excerpt. The lower plot shows 12 formant-corrected harmonics across stable voiced frames of the full recording, strongest in each frame shown in yellow. The timelines differ.',
    whole:'Every recording fills its own time axis from start to finish. The full view was added after the blind choices.'
  })[mode]
  for (const [j,x] of trial.sides.entries()) {
    const button = byId('choose'+j)
    button.disabled = shown
    button.textContent = shown ? (x.light ? 'Listener choice · Light' : 'Listener mean · Medium') : 'Choose '+sideLabel(j).toLowerCase()
    button.className = shown && x.light ? 'chosen' : ''
    const graph = byId('graph'+j)
    graph.className = 'chart '+mode+' '+x.side
    const img = byId('image'+j)
    img.src = 'blind/'+trial.id+'-'+(mode==='whole' ? 'whole-'+x.side : mode)+'.png'
    img.alt = sideLabel(j)+' spectrogram, '+trial.type
    byId('duration'+j).textContent = mode==='whole' ? x.seconds.toFixed(2)+' s' : Math.min(2.4,x.seconds).toFixed(2)+' s'
    byId('description'+j).hidden = !shown
    byId('description'+j).innerHTML = !shown ? '' :
      '<strong>Listeners '+x.y.toFixed(2)+' &nbsp;·&nbsp; Model '+x.p.toFixed(3)+'</strong><br>'+
      'Four votes &nbsp;'+x.votes.join(' / ')+'<br>Full length '+x.seconds.toFixed(2)+' s<br>'+
      'H1 relative to level '+signed(x.h1,1)+' dB<br>Spectral slope '+signed(x.tilt,2)+' dB/octave'
  }
  byId('verdict').textContent = !shown ? 'Which voice did listeners rate lighter?' :
    feedback+' · '+sideLabel(correct)+' was lighter by '+Math.abs(trial.sides[1].y-trial.sides[0].y).toFixed(2)+' points.'
  byId('observed').textContent = !shown ? '' :
    'My initial pick was '+sideLabel(trial.raw).toLowerCase()+'. With the extra view I chose '+sideLabel(trial.controlled).toLowerCase()+
    '. The model gap was '+trial.gap.toFixed(4)+' points and the pitch gap was '+Math.abs(trial.st).toFixed(2)+' semitones.'
  byId('show').disabled = shown
  const right = Array.from(answers.entries()).filter(([k,v])=>data.pairs[k].sides[v].light).length
  byId('total').textContent = answers.size ? right+' of '+answers.size+' choices matched the listeners' : 'No choices recorded'
  byId('previous').disabled = pos===0
  byId('next').disabled = pos===data.pairs.length-1
}

function reveal(choice) {
  const k = Number(select.value)
  if (seen.has(k)) return
  if (choice !== undefined) answers.set(k,choice)
  seen.add(k)
  renderTrial()
}
function move(step) {
  select.value = String(Math.max(0,Math.min(data.pairs.length-1,Number(select.value)+step)))
  renderTrial()
}
function plots() {
  const key = byId('model').value
  for (let j=0;j<2;j++) {
    const x = n => 42+(n-1)*50
    const y = n => 314-(n-1)*50
    let body = '<path fill="#d9efe7" d="M42 314V289L317 14H342V39L67 314Z"/>'
    for(let n=1;n<=7;n++) {
      body += '<path stroke="#d3dfe4" d="M'+x(n)+' 14V314M42 '+y(n)+'H342"/><text x="'+x(n)+'" y="331">'+n+'</text><text x="29" y="'+(y(n)+4)+'">'+n+'</text>'
    }
    body += '<path stroke="#187a69" d="M42 314L342 14"/><text x="192" y="349">Model score →</text><text transform="translate(12 164) rotate(-90)">Listener mean →</text>'
    const points = data.scores[key]
    const ids = data.y.map((value,i)=>i).sort((a,b)=>data.y[b]-data.y[a])
    let error = 0, misses = 0
    for (const i of ids) {
      const a = points[i][j], b = data.y[i]
      const light = b<3.4
      if (light && a>=3.4) misses++
      error += Math.abs(a-b)
      body += '<circle cx="'+x(a)+'" cy="'+y(b)+'" r="'+(light?4:3.3)+'" fill="'+(light?'#b6491c':'#175c9e')+'" opacity=".65"><title>Model '+a.toFixed(3)+' · Listeners '+b.toFixed(2)+' · Error '+signed(a-b,3)+'</title></circle>'
    }
    byId('plot'+j).innerHTML = body
    byId('error'+j).textContent = 'Mean absolute error '+(error/ids.length).toFixed(3)+' · Light misses '+misses+' of 16'
  }
}
select.onchange = view.onchange = renderTrial
byId('previous').onclick = () => move(-1)
byId('next').onclick = () => move(1)
byId('choose0').onclick = () => reveal(0)
byId('choose1').onclick = () => reveal(1)
byId('show').onclick = () => reveal()
byId('reset').onclick = () => { answers.clear(); seen.clear(); select.value='0'; view.value='raw'; renderTrial() }
byId('model').onchange = plots
renderTrial()
plots()
