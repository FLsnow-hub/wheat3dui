import {
  $,
  $$,
  main,
  icon,
  iconButton,
  titleBar,
  flow,
  api,
  post,
  currentTask,
  esc,
  fmt,
  fileTitle,
  descriptionList,
  taskLink,
  loading,
  badge,
  state,
  empty,
  newButton,
  toast,
  params,
} from './common.js'
import { mountViewer, taskCloud } from './viewer.js'

const t = await currentTask('结果分析')
if (t && state(t) === 'failed') {
  main.innerHTML =
    titleBar('结果分析') +
    `<section class="panel">${empty('circle-alert', '点云解析失败', t.parseMessage, newButton)}</section>`
} else if (t) render()

function render() {
  const done = !!t.processedSummary,
    q = t.qualityReport
  const complete = !!(t.completionPath && t.completionSummary && t.completedAt >= t.processedAt)
  let variant = complete && params.get('view') === 'completed' ? 'completed' : done ? 'processed' : 'raw'
  const labels = { raw: '原始点云', processed: '预处理结果', completed: '补全结果' }
  const data = { raw: t, processed: t.processedSummary, completed: t.completionSummary }
  const measures = [
    ['height', '株高', 'lengthUnit', 'move-vertical'],
    ['width', '冠层宽度', 'lengthUnit', 'move-horizontal'],
    ['recommendedVolume', '推荐体积', 'volumeUnit', 'box'],
    ['density', '点云体积密度', 'densityUnit', 'chart-scatter'],
  ]
  const cached = {}
  function getCloud(key) {
    return (cached[key] ??= taskCloud(t, key).catch((err) => {
      delete cached[key]
      throw err
    }))
  }
  main.innerHTML =
    titleBar('结果分析', flow(t.taskId, done)) +
    `<div class="stack">
    <section class="panel pad analysis">
      <div class="row-between">
        <div class="source"><h2>${esc(fileTitle(t))}</h2>${badge(t)}
          <p>${esc([t.variety, t.plot, t.stage, t.collectDate].filter(Boolean).join(' · '))}</p></div>
        <div class="actions">
          <a class="btn" href="${taskLink('config', t.taskId)}">${icon('sliders-horizontal', 16)}${done ? '调整参数' : '配置处理'}</a>
          <a class="btn primary" href="${taskLink('export', t.taskId)}">${icon('download', 16)}导出报告</a>
        </div>
      </div>
      <div class="canvas-stage">
        <div class="row-between">
          <div class="actions">
            <div class="switch-sample" id="viewMode">
              ${done ? '<button data-mode="both">双屏对比</button>' : ''}
              <button data-mode="raw">原始点云</button>
              ${done ? '<button data-mode="processed">预处理</button>' : ''}
              ${complete ? '<button data-mode="completed">补全</button>' : ''}
            </div>
            ${complete ? '<button class="text-link" id="contrast">对比补全结果</button>' : ''}
          </div>
          <div class="actions viewer-tools">
            <div id="views">${[
              ['front', '正视'],
              ['side', '侧视'],
              ['top', '俯视'],
            ]
              .map(([v, name]) => `<button type="button" data-view="${v}">${name}</button>`)
              .join('')}</div>
            <span class="divider"></span>
            ${iconButton('palette', '切换高度色谱和原始颜色', 'id="color" aria-pressed="false"')}
            ${iconButton('camera', '保存点云截图', 'id="btnShot"')}
            ${iconButton('expand', '放大视图', 'id="expand" aria-pressed="false"')}
          </div>
        </div>
        <div class="viewport"></div>
        <div class="row-between caption"><span>${icon('hand', 15)} 拖动旋转 · 滚轮或双指缩放 · 双击复位</span><div><i></i><span id="legendText">低 → 高</span></div></div>
      </div>
      <div id="warning" aria-live="polite"></div>
      <div id="completion"></div>
    </section>
    <section class="panel pad">
      <div class="row-between"><h2>三维表型指标</h2><small id="metricBasis"></small></div>
      <div class="metrics" id="metrics"></div>
    </section>
    <div class="detail-grid">
      <section class="panel pad">
        <div class="row-between"><h2>处理效果</h2>${q ? `<span class="status ${q.warnings.length ? 'uploaded' : ''}">${esc(q.qualityLevel)}</span>` : ''}</div>
        ${
          q
            ? descriptionList([
                ['处理引擎', 'Open3D ' + (t.processingEngine?.version || '')],
                ['处理步骤', t.processSteps.join(' → ') || '仅提取表型'],
                ['点数变化', fmt(q.originalPointCount) + ' → ' + fmt(q.finalPointCount)],
                ['总减少率', fmt(q.totalReductionRate) + '%'],
                ['耗时', fmt(q.processingTimeSeconds, 4) + ' s'],
              ]) +
              `<details><summary>点数与指标变化</summary>${descriptionList([
                ['有效 / 非法坐标', fmt(q.validPointCount) + ' / ' + fmt(q.invalidPointCount)],
                ['去噪后点数', fmt(q.afterDenoisePointCount)],
                ['去噪移除', fmt(q.denoiseRemovedCount)],
                ['下采样后点数', fmt(q.afterDownsamplePointCount)],
                ['下采样移除', fmt(q.downsampleRemovedCount)],
                ['株高变化率', q.heightChangeRate + '%'],
                ['宽度变化率', q.widthChangeRate + '%'],
                ['推荐体积变化率', q.recommendedVolumeChangeRate + '%'],
              ])}</details>`
            : empty(
                'sliders-horizontal',
                '尚未运行预处理',
                '当前指标基于原始点云。',
                `<a class="btn" href="${taskLink('config', t.taskId)}">配置处理</a>`,
              )
        }
      </section>
      <section class="panel pad"><h2>点云几何详情</h2><div id="geometry"></div></section>
      <section class="panel pad"><h2>任务摘要</h2>
        ${descriptionList([
          ['任务编号', t.taskId],
          ['原始文件', fileTitle(t)],
          ['坐标单位 / 高度轴', t.coordinateUnit + ' / ' + t.verticalAxis],
          ['创建时间', t.createdAt],
          ['处理时间', t.processedAt],
          ['备注', t.note || '—'],
        ])}
      </section>
      <section class="panel pad"><h2>多样本对比</h2>
        <p class="blurb">选择 2 至 8 个样本，对比株高、冠层宽度和几何体积。同一品种、地块在不同日期的数据可查看长势变化。</p>
        <a class="btn" href="compare.html?add=${encodeURIComponent(t.taskId)}">${icon('git-compare-arrows')}加入对比</a>
      </section>
    </div></div>`
  const viewer = mountViewer($('.viewport'), {
    onChange: (mode) =>
      $$('[data-view]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === mode)),
  })
  function show(mode) {
    if (mode !== 'both') variant = mode
    else if (variant === 'raw') variant = 'processed'
    $$('[data-mode]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.mode === mode))
    const keys = mode === 'both' ? ['raw', variant] : [variant]
    viewer.show(keys.map((key) => ({ label: labels[key], cloud: getCloud(key) })))
    if (complete) $('#contrast').textContent = variant === 'completed' ? '对比预处理结果' : '对比补全结果'
    const current = data[variant],
      m = current.metrics
    $('#metricBasis').textContent = labels[variant] + ' · ' + fmt(current.pointCount) + ' 点'
    $('#metrics').innerHTML = measures
      .map(([key, label, unit, symbol]) => {
        const before = t.metrics[key],
          v = m[key],
          digits = unit === 'lengthUnit' ? 2 : 3
        return `<div class="metric"><span>${icon(symbol, 18)}${label}</span>
        <strong>${fmt(v, digits)} <small>${esc(m[unit])}</small></strong>
        <small>${variant === 'raw' ? '原始数据' : '原始 ' + fmt(before, digits) + ' ' + esc(m[unit])}</small></div>`
      })
      .join('')
    const dim = current.dimensionsDisplay
    $('#geometry').innerHTML =
      descriptionList([
        ['数据量 / 预览点数', fmt(current.pointCount) + ' / ' + fmt(Math.min(48000, current.pointCount))],
        [
          'X / Y / Z 跨度',
          [dim.spanX, dim.spanY, dim.spanZ].map((v) => fmt(v, 3)).join(' / ') + ' ' + dim.unit,
        ],
        [m.verticalAxis + ' 轴 P5–P95 高度', fmt(m.height) + ' ' + m.lengthUnit],
        ['推荐体积算法', m.recommendedVolumeMethod],
        ['平均最近邻间距', fmt(m.meanPointSpacing, 5) + ' ' + m.lengthUnit],
      ]) +
      `<details><summary>更多几何参数</summary>${descriptionList([
        ['包围盒体积', fmt(m.volume, 3) + ' ' + m.volumeUnit],
        ['凸包体积', fmt(m.convexHullVolume, 3) + ' ' + m.volumeUnit],
        ['体素占据体积', fmt(m.occupiedVoxelVolume, 3) + ' ' + m.volumeUnit],
        ['点云密度', fmt(m.density, 3) + ' ' + m.densityUnit],
        [
          '坐标中心',
          Object.values(current.center)
            .map((v) => fmt(v, 6))
            .join(' / ') +
            ' ' +
            t.coordinateUnit,
        ],
      ])}</details>`
  }
  $$('[data-mode]').forEach((b) => (b.onclick = () => show(b.dataset.mode)))
  $$('[data-view]').forEach((b) => (b.onclick = () => viewer.action(b.dataset.view)))
  $('#btnShot').onclick = () => {
    if (!viewer.capture()) toast('请等待点云加载完成', true)
  }
  $('#color').onclick = (e) => {
    const original = e.currentTarget.ariaPressed !== 'true'
    e.currentTarget.setAttribute('aria-pressed', original)
    viewer.color(original)
    $('#legendText').textContent = original ? '原始色 · 无色点按高度显示' : '低 → 高'
    $('.caption i').hidden = original
  }
  const expand = $('#expand'),
    stage = $('.canvas-stage')
  function enlarge(value) {
    stage.classList.toggle('enlarged', value)
    expand.innerHTML = icon(value ? 'minimize' : 'expand')
    expand.title = value ? '退出放大' : '放大视图'
    expand.setAttribute('aria-pressed', value)
    expand.setAttribute('aria-label', expand.title)
    for (const el of [
      $('#site'),
      $('footer'),
      ...$$('main > .titlebar,.stack > :not(.analysis),.analysis > :not(.canvas-stage)'),
    ])
      el.inert = value
    expand.focus({ preventScroll: true })
  }
  expand.onclick = () => enlarge(!stage.classList.contains('enlarged'))
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && stage.classList.contains('enlarged')) enlarge(false)
  })
  if (q?.warnings?.length)
    $('#warning').innerHTML =
      `<div class="notice">${icon('circle-alert', 16)}<span>${esc(q.qualityLevel)}　${q.warnings.map(esc).join('<br>')}</span></div>`
  if (complete) {
    $('#contrast').onclick = () => {
      variant = variant === 'completed' ? 'processed' : 'completed'
      show('both')
    }
    const report = t.completionReport
    $('#completion').innerHTML = `<details><summary>自监督补全 · WheatPC-SSL</summary>${descriptionList([
      ['模型', report.modelName],
      [
        '输入 / 预测 / 输出点数',
        [report.sourcePointCount, report.predictedMissingPointCount, report.completedPointCount]
          .map((v) => fmt(v))
          .join(' / '),
      ],
      ['新增点数比例', report.pointAdditionRate + '%'],
      ['代理 Chamfer', report.proxyChamfer],
      ['推理耗时', report.inferenceTimeSeconds + ' s'],
      ['推理设备', report.device],
      ['株高变化率', report.heightChangeRate + '%'],
      ['宽度变化率', report.widthChangeRate + '%'],
      ['推荐体积变化率', report.recommendedVolumeChangeRate + '%'],
    ])}<small>${esc(report.scientificNote)}</small></details>`
  } else if (done) {
    api('/api/completion/status')
      .then((model) => {
        if (!model.ready) return
        $('#completion').innerHTML = `<div class="below">
        <small>${params.get('completion') === 'failed' ? '补全失败，预处理结果已保存。' : 'WheatPC-SSL 已就绪'}</small>
        <button id="complete" class="btn sm">运行自监督补全</button></div>`
        $('#complete').onclick = async (e) => {
          const done = loading(e.currentTarget, '补全中…')
          try {
            await api('/api/completion/run', post({ taskId: t.taskId }))
            location.replace(taskLink('result', t.taskId) + '&view=completed')
          } catch (err) {
            toast(err.message, true)
            done()
          }
        }
      })
      .catch(() => {})
  }
  show(done ? 'both' : 'raw')
}
