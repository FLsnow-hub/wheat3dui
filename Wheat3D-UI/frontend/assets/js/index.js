import {
  $,
  $$,
  main,
  icon,
  iconButton,
  api,
  samples,
  thumb,
  showService,
  fmt,
  esc,
  empty,
  newButton,
  fileTitle,
  taskLink,
  badge,
  state,
  dialog,
} from './common.js'
import { mountViewer, sampleCloud } from './viewer.js'

const shortcuts = [
  ['config', 'box', '点云处理', '去噪与下采样'],
  ['result', 'chart-no-axes-combined', '结果分析', '查看三维表型指标'],
  ['compare', 'columns-2', '多样本对比', '对比样本与长势'],
  ['export', 'file-chart-column', '报告导出', '下载数据与报告'],
]
main.innerHTML = `
  <section class="hero">
    <div class="hero-content">
      <div class="eyebrow"><i></i>WHEAT3D <span>/</span> PHENOTYPING</div>
      <h1>小麦三维表型分析<span>与长势监测</span></h1>
      <p>从三维点云到表型指标，洞察小麦生长变化。</p>
      <div class="actions">
        <a href="upload.html" class="btn start">${icon('plus', 20)}新建分析任务</a>
        <button class="btn tutorial" id="try">${icon('circle-play', 19)}体验示例</button>
      </div>
    </div>
    <div class="target" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
    <button class="scan" aria-label="打开三维点云预览">
      <svg width="85" height="48" viewBox="0 0 85 48" fill="none" aria-hidden="true">
        <path d="M10 10L41 41H85" stroke="white" stroke-opacity=".7"/>
        <circle cx="10" cy="10" r="9" stroke="white" stroke-opacity=".7"/><circle cx="10" cy="10" r="4" fill="#e2ffaa"/>
      </svg>
      ${icon('box', 16)}3D 点云预览
    </button>
  </section>
  <section class="quick" aria-label="快速入口">
    ${shortcuts
      .map(
        ([url, symbol, title, description]) => `<a class="panel shortcut ${url}" href="${url}.html">
      <span class="tile">${icon(symbol, 27)}</span>
      <div><h2>${title}</h2><p>${description}</p></div>${icon('arrow-up-right', 19)}
    </a>`,
      )
      .join('')}
  </section>
  <div class="home-grid">
    <section class="panel library">
      <div class="row-between library-top">
        <div class="tabs">
          <button id="examples" aria-pressed="true">示例样本</button>
          <button id="recent" aria-pressed="false">最近任务</button>
        </div>
        <a href="task.html" class="text-link">任务中心 ${icon('arrow-right', 16)}</a>
      </div>
      <div id="list"></div>
    </section>
    <section class="panel preview">
      <div class="row-between"><h2>三维点云预览</h2>${iconButton('expand', '放大查看', 'id="full"')}</div>
      <div class="viewport" id="overview"></div>
    </section>
  </div>`

let selected = samples[2],
  tasks = null,
  failed = false,
  interacted = false
const viewer = mountViewer($('#overview'), { compact: true })
function updatePreview(s) {
  selected = s
  $$('.sample-row').forEach((row) => row.classList.toggle('selected', row.dataset.code === s.code))
  $$('.row-sample').forEach((button) => button.setAttribute('aria-pressed', button.dataset.code === s.code))
  viewer.show([{ label: '样本 ' + s.code + ' · ' + s.stage, cloud: sampleCloud(s) }])
}
function showSamples() {
  $('.preview h2').textContent = '三维点云预览'
  $('#examples').setAttribute('aria-pressed', 'true')
  $('#recent').setAttribute('aria-pressed', 'false')
  $('#list').innerHTML =
    `<div class="sample-grid list-heading"><span>样本名称</span><span>生育期</span><span>点数</span><span>采集日期</span><span>操作</span></div>
    ${samples
      .map(
        (s) => `<div class="sample-grid sample-row" data-code="${s.code}">
        <button class="row-sample" data-code="${s.code}" aria-pressed="${selected === s}" aria-label="预览样本 ${s.code}">
          ${thumb(s)}<span><b>样本 ${s.code}</b><small>${s.variety}</small></span>
        </button>
        <div><span class="stage stage-${s.code}">${s.stage}</span></div>
        <span>${fmt(s.pointCount)}</span>
        <span>${s.collectDate}</span>
        <a class="text-link" href="upload.html?sample=${s.code}">使用样本 ${icon('chevron-right', 15)}</a>
    </div>`,
      )
      .join('')}`
  $$('.sample-row').forEach((row, i) => {
    row.classList.toggle('selected', selected === samples[i])
    row.onclick = (e) => {
      if (e.target.closest('a')) return
      interacted = true
      updatePreview(samples[i])
      if (matchMedia('(max-width: 880px)').matches) openPreview()
    }
  })
}
function showRecent() {
  $('.preview h2').textContent = '示例点云预览'
  $('#examples').setAttribute('aria-pressed', 'false')
  $('#recent').setAttribute('aria-pressed', 'true')
  const list = $('#list')
  if (failed) {
    list.innerHTML = empty(
      'circle-alert',
      '暂时无法读取任务',
      '请检查服务连接。',
      '<button id="reload" class="btn sm">重新加载</button>',
    )
    $('#reload').onclick = loadRecent
  } else if (!tasks) {
    list.innerHTML = '<div class="skeleton">读取任务中…</div>'
  } else if (!tasks.length) {
    list.innerHTML = empty('folder-open', '暂无分析任务', '新建任务后，可在这里继续分析。', newButton)
  } else {
    list.innerHTML =
      `<div class="sample-grid recent list-heading"><span>文件名称</span><span>状态</span><span>原始点数</span><span>创建日期</span><span>操作</span></div>` +
      tasks
        .slice(0, 3)
        .map((t) => {
          const url =
            state(t) === 'failed'
              ? 'task.html'
              : taskLink(state(t) === 'processed' ? 'result' : 'config', t.taskId)
          return `<a href="${url}" class="sample-grid recent sample-row">
        <span class="row-sample">${icon('file-box', 25)}<span><b>${esc(fileTitle(t))}</b><small>${esc([t.variety, t.stage].filter(Boolean).join(' · '))}</small></span></span>
        <div>${badge(t)}</div><span>${fmt(t.pointCount)}</span><span>${esc(t.createdAt?.slice(0, 10))}</span>
        <span class="text-link">${state(t) === 'failed' ? '管理任务' : state(t) === 'processed' ? '查看结果' : '继续处理'} ${icon('chevron-right', 15)}</span>
      </a>`
        })
        .join('')
  }
}
async function loadRecent() {
  failed = false
  try {
    tasks = (await api('/api/tasks')).tasks
    showService(true)
  } catch {
    failed = true
    showService(false)
  }
  if ($('#recent').ariaPressed === 'true' || (!interacted && tasks?.length)) showRecent()
}
function openPreview() {
  interacted = true
  const modal = dialog(
    `<div class="viewport"></div>
    <div class="dialog-actions">
      <div class="switch-sample">${samples.map((s) => `<button data-code="${s.code}">样本 ${s.code}</button>`).join('')}</div>
      <a class="btn primary">使用样本 ${icon('arrow-right', 16)}</a>
    </div>`,
    '三维点云预览 · 模拟样本',
    'sample-dialog',
  )
  const big = mountViewer($('.viewport', modal))
  function pick(s) {
    updatePreview(s)
    big.show([{ label: '样本 ' + s.code + ' · ' + s.stage, cloud: sampleCloud(s) }])
    $('.btn.primary', modal).href = 'upload.html?sample=' + s.code
    $$('[data-code]', modal).forEach((b) => b.setAttribute('aria-pressed', b.dataset.code === s.code))
  }
  $$('[data-code]', modal).forEach((b, i) => (b.onclick = () => pick(samples[i])))
  pick(selected)
  modal.addEventListener('close', () => big.destroy(), { once: true })
}
$('#examples').onclick = () => {
  interacted = true
  showSamples()
}
$('#recent').onclick = () => {
  interacted = true
  showRecent()
}
$('#try').onclick = $('.scan').onclick = $('#full').onclick = openPreview
showSamples()
updatePreview(selected)
loadRecent()
