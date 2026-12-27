import {
  $,
  $$,
  main,
  icon,
  iconButton,
  api,
  esc,
  fmt,
  samples,
  samplePath,
  thumb,
  titleBar,
  flow,
  stages,
  descriptionList,
  loading,
  selectTask,
  taskLink,
  clearTask,
  confirmAction,
} from './common.js'
import { mountViewer, sampleCloud } from './viewer.js'

const fields = ['variety', 'plot', 'collectDate', 'stage', 'coordinateUnit', 'verticalAxis', 'note']
main.innerHTML =
  titleBar('新建分析任务', flow()) +
  `
  <form class="work-grid" id="taskForm" novalidate>
    <div class="stack">
      <section class="panel pad">
        <div class="row-between"><h2>选择点云数据</h2>
          <button type="button" class="text-link quiet" id="reset">${icon('rotate-ccw', 15)}重置</button>
        </div>
        <div class="drop" id="drop">
          <input type="file" id="pcFile" accept=".ply,.xyz,.pcd" aria-label="选择点云文件">
          <span class="drop-icon">${icon('cloud-upload', 29)}</span>
          <p>将文件拖到这里，或 <b>点击上传</b></p>
          <small>PLY、XYZ、PCD 格式 · 建议小于 200 MB</small>
        </div>
        <div id="picked" class="picked" hidden></div>
        <div id="fileError" class="error" role="alert"></div>
        <div class="split-label">或选择模拟样本</div>
        <div class="sample-buttons">${samples
          .map(
            (s) => `<button type="button" data-code="${s.code}" aria-pressed="false">
          ${thumb(s)}<span><b>样本 ${s.code}</b><small>${s.stage}</small></span>${icon('check', 16)}</button>`,
          )
          .join('')}</div>
      </section>
      <section class="panel pad">
        <h2>样本信息</h2>
        <div class="fields">
          <label>品种<input name="variety" id="variety" placeholder="例如 济麦22" required maxlength="128"></label>
          <label>地块 / 区域<input name="plot" id="plot" placeholder="例如 地块A-3号田" required maxlength="128"></label>
          <label>采集日期<input name="collectDate" id="date" type="date" required></label>
          <label>生育期<select name="stage" id="stage" required><option value="">请选择生育期</option>${stages.map((s) => `<option>${s}</option>`).join('')}</select></label>
          <label>坐标单位<select name="coordinateUnit" id="coordinateUnit">
            <option value="m">米 (m)</option><option value="cm">厘米 (cm)</option><option value="mm">毫米 (mm)</option>
            <option value="unitless">无单位 / 归一化坐标</option></select></label>
          <label>植株高度方向<select name="verticalAxis" id="verticalAxis"><option value="z">Z 轴</option><option value="y">Y 轴</option><option value="x">X 轴</option></select></label>
        </div>
        <div class="advice">${icon('info', 16)}请按采集设置核对坐标单位和高度方向，两者会影响株高和体积。</div>
        <label>备注（选填）<textarea name="note" id="note" rows="2" placeholder="采集设备、天气或样本说明" maxlength="3000"></textarea></label>
      </section>
    </div>
    <aside class="panel pad summary">
      <h2>任务预览</h2><div class="preview-area" hidden></div>
      <div id="summary"></div>
      <div class="commit">
      <div class="error" role="alert" id="submitMsg"></div>
      <button class="btn primary wide" id="submitBtn">创建任务并配置 ${icon('arrow-right')}</button>
      </div>
    </aside>
  </form>`

const form = $('#taskForm'),
  fileInput = $('#pcFile'),
  drop = $('#drop'),
  picked = $('#picked'),
  preview = $('.preview-area')
let sample,
  file,
  viewer,
  busy = false
const value = (k) => form.elements[k].value.trim()
function update() {
  const rows = [
    ['数据来源', sample ? '模拟样本' : file ? '文件上传' : '待选择'],
    ['文件名称', file?.name || sample?.fileName],
  ]
  if (sample) rows.push(['原始点数', fmt(sample.pointCount)])
  rows.push(
    ['品种', value('variety') || '—'],
    ['地块', value('plot') || '—'],
    ['采集日期', value('collectDate') || '—'],
    ['生育期', value('stage') || '—'],
    [
      '坐标单位 / 高度轴',
      (value('coordinateUnit') === 'unitless' ? '无单位' : value('coordinateUnit')) +
        ' / ' +
        value('verticalAxis').toUpperCase(),
    ],
  )
  $('#summary').innerHTML = descriptionList(rows)
}
function display() {
  $('#fileError').textContent = $('#submitMsg').textContent = ''
  const hasData = !!(file || sample)
  preview.hidden = !sample
  if (sample) {
    viewer ??= mountViewer(preview, { compact: true })
    viewer.show([{ label: sample.stage, cloud: sampleCloud(sample) }])
  } else {
    viewer?.destroy()
    viewer = null
    preview.replaceChildren()
  }
  drop.hidden = hasData
  picked.hidden = !hasData
  if (hasData) {
    picked.innerHTML = `${icon('file-box', 29)}<span><b>${esc(file?.name || sample.fileName)}</b><small>${sample ? '示例 ' + sample.code + ' · ' + fmt(sample.pointCount) + ' 点' : fmt(file.size / 1024, 1) + ' KB'}</small></span>${iconButton('x', '移除文件')}`
    $('button', picked).onclick = () => {
      removeSample()
      file = null
      fileInput.value = ''
      display()
      fileInput.focus()
    }
  }
  $$('.sample-buttons button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.code === sample?.code))
  update()
}
// Never transfer demonstration metadata to an actual upload.
function removeSample() {
  if (sample) {
    form.reset()
    sample = null
  }
}
function pick(s) {
  sample = s
  fileInput.value = ''
  file = null
  for (const k of fields) form.elements[k].value = s[k] ?? (k === 'coordinateUnit' ? 'm' : 'z')
  display()
}
function chooseFile(files) {
  if (!files?.length || busy) return
  const next = files[0]
  if (files.length > 1 || !/\.(ply|xyz|pcd)$/i.test(next.name) || !next.size) {
    $('#fileError').textContent = '请选择一个非空的 PLY、XYZ 或 PCD 文件。'
    fileInput.value = ''
    return
  }
  removeSample()
  file = next
  display()
}
fileInput.onchange = () => chooseFile(fileInput.files)
drop.ondragover = (e) => {
  e.preventDefault()
  drop.classList.add('over')
}
drop.ondragleave = () => drop.classList.remove('over')
drop.ondrop = (e) => {
  e.preventDefault()
  drop.classList.remove('over')
  chooseFile(e.dataTransfer.files)
}
form.oninput = (e) => {
  e.target.removeAttribute('aria-invalid')
  $('#submitMsg').textContent = ''
  update()
}
$('#reset').onclick = async () => {
  if (
    (sample || file || value('variety') || value('note') || value('plot')) &&
    !(await confirmAction('重置表单', '清空本页选择的文件和样本信息，已创建的任务会保留。', '重置'))
  )
    return
  form.reset()
  sample = file = null
  display()
}
$$('.sample-buttons button').forEach((b, i) => (b.onclick = () => pick(samples[i])))
const preset = samples.find((s) => s.code === new URLSearchParams(location.search).get('sample'))
preset ? pick(preset) : display()
form.onsubmit = async (e) => {
  e.preventDefault()
  if (busy) return
  if (!sample && !file) {
    $('#fileError').textContent = '请上传点云文件，或选择一个模拟样本。'
    fileInput.focus()
    return
  }
  for (const k of fields) {
    const el = form.elements[k]
    if (el.required && !value(k)) {
      el.setAttribute('aria-invalid', 'true')
      el.focus()
      $('#submitMsg').textContent = '请填写' + el.closest('label').firstChild.textContent + '。'
      el.reportValidity()
      return
    }
  }
  busy = true
  const done = loading($('#submitBtn'), '正在上传并解析…')
  const data = new FormData(form)
  for (const k of fields) data.set(k, value(k))
  $('.stack', form).inert = true
  $('#submitMsg').textContent = ''
  try {
    if (sample) {
      const res = await fetch(samplePath(sample))
      if (!res.ok) throw new Error('示例文件读取失败')
      data.set('file', await res.blob(), sample.fileName)
    } else data.set('file', file)
    const { task } = await api('/api/upload', { method: 'POST', body: data })
    clearTask()
    selectTask(task)
    location.assign(taskLink('config', task.taskId))
  } catch (e) {
    $('#submitMsg').textContent = e.message
    $('#submitMsg').scrollIntoView({ block: 'nearest' })
    busy = false
    done()
    $('.stack', form).inert = false
  }
}
window.addEventListener('pageshow', (e) => {
  if (e.persisted && busy) location.reload()
})
