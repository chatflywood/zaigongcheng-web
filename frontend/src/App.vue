<script setup>
import { ref, onMounted, onUnmounted, computed, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useGlobalData } from './composables/useGlobalData'
import { useHistoryCenter } from './composables/useHistoryCenter'
import { useAppTools } from './composables/useAppTools'

const router = useRouter()
const route = useRoute()
const backupInputEl = ref(null)
function triggerLocalRestorePicker() {
  backupInputEl.value?.click?.()
}

const {
  zaigongData, budgetData, zaigongLatestData, budgetLatestData,
  zaigongLatestRecordId, budgetLatestRecordId,
  zaigongLatestDate, budgetLatestDate,
  zaigongDate, budgetDate,
  zaigongSnapshotLabel, budgetSnapshotLabel,
  zaigongFourClassWarnings,
  canShowKeyIndicators, readinessText, periodNotice,
  onZaigongRestoreLatest, onBudgetRestoreLatest, restoreCurrentModuleLatest,
  loadLatestDataOnMount,
  formatHistoryTime, formatFileDate,
} = useGlobalData()

const {
  historyCenterVisible, historyCenterLoading, historyTab,
  zaigongHistory, budgetHistory,
  zaigongCompareSelection, budgetCompareSelection,
  zaigongCompareResult, budgetCompareResult,
  historySections, trendPoints,
  openHistoryCenter, closeHistoryCenter,
  isSelectedForCompare, selectCompareRecord,
  getRecordDateLabel,
} = useHistoryCenter()

const {
  showDataManager, dmZaigongFile, dmZaigongFileName, dmZaigongMsg, dmZaigongMsgType, dmZaigongLoading,
  dmBudgetFile, dmBudgetFileName, dmBudgetMsg, dmBudgetMsgType, dmBudgetLoading,
  dmZaigongBusinessDate, dmBudgetBusinessDate, dmTargetValue, dmRateTarget, dmZaigongInput, dmBudgetInput,
  openDataManager, persistDmRateTarget, dmPickZaigong, dmPickBudget,
  dmOnZaigongFile, dmOnBudgetFile, dmDropZaigong, dmDropBudget,
  dmUploadZaigong, dmUploadBudget,
  daysSince, dmFreshClass,
  notifyModalVisible, notifyProvider, notifyWebhookInput, notifyAutoPush, notifyConfigured, notifyMaskedUrl,
  notifySaving, notifyTesting, notifyMsg, notifyMsgType,
  openNotifyModal, saveNotify, testNotify, clearNotify,
  moreMenuOpen, briefGenerating, navPushing, presentationMode,
  toggleMoreMenu, closeMoreMenu, handleGenerateBrief, handleNavPush, togglePresentationMode,
  backupStatus, backupLoading, backupMsg, backupMsgType,
  handleExportBackup, handleRestoreBackupFile, formatBytes,
} = useAppTools()

// ── 当前路由相关 ──

const currentRouteName = computed(() => route.name)
const isAnalystMode = computed(() => route.name !== 'key-indicators')
const currentMonthLabel = computed(() => {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const q = Math.ceil((now.getMonth() + 1) / 3)
  return `${y}.${m} · 第 ${q} 季度`
})

async function switchView(view) {
  await router.push({ name: view })
  if (view !== 'key-indicators') presentationMode.value = false
}

function dmAnalyze(view) {
  showDataManager.value = false
  router.push({ name: view })
}

// ── 快照跳转 ──

const { openZaigongSnapshot: openZaigongSnap, openBudgetSnapshot: openBudgetSnap } = useGlobalData()

async function openZaigongSnapshotAndNav(recordId) {
  await openZaigongSnap(recordId)
  router.push({ name: 'zaigong' })
  closeHistoryCenter()
}

async function openBudgetSnapshotAndNav(recordId) {
  await openBudgetSnap(recordId)
  router.push({ name: 'budget' })
  closeHistoryCenter()
}

function restoreAndGoLatest(sectionKey) {
  if (sectionKey === 'zaigong') {
    onZaigongRestoreLatest()
    router.push({ name: 'zaigong' })
  } else {
    onBudgetRestoreLatest()
    router.push({ name: 'budget' })
  }
}

// ── 生命周期 ──

function handleDocClick(e) {
  if (!e.target.closest('.more-menu-wrap')) closeMoreMenu()
}

onMounted(() => {
  loadLatestDataOnMount()
  document.addEventListener('click', handleDocClick)
})

onUnmounted(() => {
  document.removeEventListener('click', handleDocClick)
})
</script>


<template>
  <div class="app-shell" :class="{ 'presentation-mode': presentationMode }">

    <!-- ── Sidebar ───────────────────────────────────────── -->
    <aside class="app-sidebar" v-if="!presentationMode">
      <div class="sidebar-brand">
        <div class="brand-mark">CTC</div>
        <div>
          <div class="brand-name">工程数据分析</div>
          <span class="brand-sub">仙桃 · 云网运营部</span>
        </div>
      </div>

      <nav class="sidebar-nav">
        <div class="side-section" data-group="nav">
          <div class="side-label">分析</div>
          <div class="side-link"
            :class="{ active: currentRouteName === 'key-indicators', disabled: !canShowKeyIndicators }"
            @click="canShowKeyIndicators && switchView('key-indicators')"
          >
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><path d="M3 11a5 5 0 0110 0M8 11l3-3" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
            <span>关键指标</span>
          </div>
          <div class="side-link" :class="{ active: currentRouteName === 'zaigong' }" @click="switchView('zaigong')">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><path d="M8 2l6 3-6 3-6-3 6-3zM2 8l6 3 6-3M2 11l6 3 6-3" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/></svg>
            <span>在建工程</span>
          </div>
          <div class="side-link" :class="{ active: currentRouteName === 'budget' }" @click="switchView('budget')">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><path d="M2 13h12M4 10v3M7 6v7M10 8v5M13 4v9" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
            <span>预算立项</span>
          </div>
        </div>
        <div class="side-section" data-group="nav">
          <div class="side-label">档案</div>
          <div class="side-link" :class="{ active: currentRouteName === 'archive' }" @click="switchView('archive')">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><rect x="2" y="5" width="12" height="9" rx="1.5" stroke="currentColor" stroke-width="1.3"/><path d="M2 5l2-3h8l2 3M6 8.5h4" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
            <span>数据档案</span>
          </div>
        </div>
        <div class="side-section" data-group="tools">
          <div class="side-label">工具</div>
          <div class="side-link" title="手机简报" :class="{ disabled: !zaigongLatestRecordId }" @click="zaigongLatestRecordId && handleGenerateBrief()">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><rect x="4" y="1.5" width="8" height="13" rx="1.5" stroke="currentColor" stroke-width="1.3"/><path d="M6 5h4M6 7.5h4M6 10h2.5" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/></svg>
            <span>{{ briefGenerating ? '生成中…' : '手机简报' }}</span>
          </div>
          <div class="side-link" title="推送播报" :class="{ disabled: !notifyConfigured || !zaigongLatestRecordId }" @click="notifyConfigured && zaigongLatestRecordId && handleNavPush()">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><path d="M14 2L7.5 8.5M14 2L10 14l-2.5-5.5L2 6l12-4z" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>
            <span>{{ navPushing ? '推送中…' : '推送播报' }}</span>
            <span v-if="!notifyConfigured" class="side-wip">未配置</span>
          </div>
          <div class="side-link" title="数据管理" @click="openDataManager">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><path d="M2 4h12M2 8h12M2 12h7" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/><circle cx="12.5" cy="12.5" r="2.5" stroke="currentColor" stroke-width="1.2"/><path d="M12.5 11.5v1l.7.7" stroke="currentColor" stroke-width="1" stroke-linecap="round"/></svg>
            <span>数据管理</span>
            <span class="side-badge-dot" :class="{ ok: zaigongLatestData && budgetLatestData }"></span>
          </div>
          <button type="button" class="side-link" title="上传历史" aria-label="上传历史" @click="openHistoryCenter">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><path d="M2 5h12v9H2V5zM2 5V3h12v2M5 2v3M11 2v3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
            <span>上传历史</span>
          </button>
          <div class="side-link" title="通知设置" @click="openNotifyModal">
            <svg class="side-icn" viewBox="0 0 16 16" fill="none"><path d="M12 5a4 4 0 0 0-8 0c0 5-2 6-2 6h12s-2-1-2-6M9 13.5a1 1 0 0 1-2 0" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
            <span>通知设置</span>
            <span v-if="notifyConfigured" class="side-dot ok"></span>
          </div>
        </div>
      </nav>

      <div class="sidebar-foot">
        <strong>当月窗口</strong>
        <span>{{ currentMonthLabel }}</span>
        <span class="side-version">v1.35.0 · 本机数据</span>
      </div>
    </aside>

    <!-- ── Canvas（路由出口） ─────────────────────────────── -->
    <main class="app-canvas">
      <div v-if="zaigongData || budgetData" class="period-status" role="status">
        <div>工程数据：{{ zaigongData?.period?.business_date || '日期未确认' }} · 预算数据：{{ budgetData?.period?.business_date || '日期未确认' }}</div>
        <div v-if="periodNotice" class="period-warning">{{ periodNotice }}</div>
      </div>
      <router-view v-slot="{ Component }">
        <keep-alive>
          <component :is="Component" />
        </keep-alive>
      </router-view>
    </main>

    <!-- ── 数据管理面板 ──────────────────────────────────── -->
    <div v-if="showDataManager" class="dm-overlay" @click.self="showDataManager = false">
      <div class="dm-panel">
        <div class="dm-head">
          <div>
            <div class="dm-eyebrow">Data Sources</div>
            <h3 class="dm-title">数据管理</h3>
          </div>
          <button class="modal-close" @click="showDataManager = false">×</button>
        </div>
        <div class="dm-body">
          <div class="dm-card">
            <div class="dm-card-header">
              <div class="dm-card-title"><span class="dm-card-icon">①</span>在建工程明细总表</div>
              <div class="dm-card-header-r">
                <div class="dm-status" :class="zaigongLatestData ? 'status-ok' : 'status-none'">{{ zaigongLatestData ? '已加载' : '未上传' }}</div>
                <button class="dm-analyze-btn" :disabled="!zaigongData && !zaigongLatestData" @click="dmAnalyze('zaigong')">分析</button>
              </div>
            </div>
            <div class="dm-freshness" :class="zaigongLatestDate ? dmFreshClass(daysSince(zaigongLatestDate)) : 'stale-none'">
              <template v-if="zaigongLatestDate">数据日期 {{ zaigongLatestDate }} · 距今 {{ daysSince(zaigongLatestDate) }} 天</template>
              <template v-else>尚未上传在建工程数据</template>
            </div>
            <div class="dm-target-row">
              <span class="dm-target-label">当期资本性支出目标</span>
              <div class="dm-target-input-wrap">
                <input type="number" v-model.number="dmTargetValue" placeholder="如 650" />
                <span class="dm-target-unit">万元</span>
              </div>
            </div>
            <label class="period-input">数据截至日期 <input v-model="dmZaigongBusinessDate" type="date" /><small>留空从文件名识别完整年月日</small></label>
            <div class="dm-zone" @dragover.prevent @drop.prevent="dmDropZaigong" @click="dmPickZaigong">
              <template v-if="dmZaigongFileName">
                <svg width="18" height="18" viewBox="0 0 20 20" fill="none"><circle cx="10" cy="10" r="9" stroke="#047857" stroke-width="1.2"/><path d="M6 10l3 3 5-5" stroke="#047857" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
                <span class="dm-zone-name">{{ dmZaigongFileName }}</span>
                <span class="dm-zone-change" @click.stop="dmZaigongFileName = ''; dmZaigongFile = null">更换</span>
              </template>
              <template v-else>
                <svg width="20" height="20" viewBox="0 0 34 34" fill="none"><rect x="4" y="7" width="26" height="22" rx="3" stroke="currentColor" stroke-width="1.2"/><path d="M11 14h12M11 18.5h8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/><path d="M21.5 3v7M18 6l3.5-3.5L25 6" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
                <span>拖拽或<em>点击选择</em> .xlsx 文件</span>
              </template>
            </div>
            <input ref="dmZaigongInput" type="file" accept=".xlsx,.xls" hidden @change="dmOnZaigongFile" />
            <div v-if="dmZaigongMsg" class="dm-msg" :class="dmZaigongMsgType">{{ dmZaigongMsg }}</div>
            <button class="dm-upload-btn" :disabled="dmZaigongLoading || !dmZaigongFileName" @click="dmUploadZaigong">{{ dmZaigongLoading ? '上传中…' : '上传在建工程数据' }}</button>
          </div>
          <div class="dm-card">
            <div class="dm-card-header">
              <div class="dm-card-title"><span class="dm-card-icon">②</span>预算执行情况（预算占用）</div>
              <div class="dm-card-header-r">
                <div class="dm-status" :class="budgetLatestData ? 'status-ok' : 'status-none'">{{ budgetLatestData ? '已加载' : '未上传' }}</div>
                <button class="dm-analyze-btn" :disabled="!budgetData && !budgetLatestData" @click="dmAnalyze('budget')">分析</button>
              </div>
            </div>
            <div class="dm-freshness" :class="budgetLatestDate ? dmFreshClass(daysSince(budgetLatestDate)) : 'stale-none'">
              <template v-if="budgetLatestDate">数据日期 {{ budgetLatestDate }} · 距今 {{ daysSince(budgetLatestDate) }} 天</template>
              <template v-else>尚未上传预算数据</template>
            </div>
            <div class="dm-target-row">
              <span class="dm-target-label">当期转固率目标</span>
              <div class="dm-target-input-wrap">
                <input
                  type="number"
                  v-model.number="dmRateTarget"
                  min="1"
                  max="100"
                  step="1"
                  placeholder="如 60"
                  @change="persistDmRateTarget"
                  @blur="persistDmRateTarget"
                />
                <span class="dm-target-unit">%</span>
              </div>
            </div>
            <label class="period-input">数据截至日期 <input v-model="dmBudgetBusinessDate" type="date" /><small>留空从文件名识别完整年月日</small></label>
            <div class="dm-zone" @dragover.prevent @drop.prevent="dmDropBudget" @click="dmPickBudget">
              <template v-if="dmBudgetFileName">
                <svg width="18" height="18" viewBox="0 0 20 20" fill="none"><circle cx="10" cy="10" r="9" stroke="#047857" stroke-width="1.2"/><path d="M6 10l3 3 5-5" stroke="#047857" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
                <span class="dm-zone-name">{{ dmBudgetFileName }}</span>
                <span class="dm-zone-change" @click.stop="dmBudgetFileName = ''; dmBudgetFile = null">更换</span>
              </template>
              <template v-else>
                <svg width="20" height="20" viewBox="0 0 34 34" fill="none"><rect x="4" y="7" width="26" height="22" rx="3" stroke="currentColor" stroke-width="1.2"/><path d="M11 14h12M11 18.5h8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/><path d="M21.5 3v7M18 6l3.5-3.5L25 6" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
                <span>拖拽或<em>点击选择</em> .xlsx 文件</span>
              </template>
            </div>
            <input ref="dmBudgetInput" type="file" accept=".xlsx,.xls" hidden @change="dmOnBudgetFile" />
            <div v-if="dmBudgetMsg" class="dm-msg" :class="dmBudgetMsgType">{{ dmBudgetMsg }}</div>
            <button class="dm-upload-btn" :disabled="dmBudgetLoading || !dmBudgetFileName" @click="dmUploadBudget">{{ dmBudgetLoading ? '上传中…' : '上传预算数据' }}</button>
          </div>

          <div class="dm-card dm-backup-card">
            <div class="dm-backup-row">
              <div class="dm-backup-left">
                <div class="dm-backup-title-row">
                  <div class="dm-card-title"><span class="dm-card-icon">③</span>数据备份与恢复</div>
                  <span class="dm-status status-ok">本机</span>
                </div>
                <p class="dm-backup-hint">包含分析库与档案 · 恢复将覆盖当前数据</p>
                <div v-if="backupStatus" class="dm-backup-meta">
                  <span class="dm-backup-chip">数据库 {{ formatBytes(backupStatus.db_size) }}</span>
                  <span class="dm-backup-chip">档案 {{ backupStatus.archive_count || 0 }} 个 · {{ formatBytes(backupStatus.archive_total_size) }}</span>
                </div>
              </div>
              <div class="dm-backup-actions">
                <button class="dm-backup-btn dm-backup-btn-primary" :disabled="backupLoading" @click="handleExportBackup">
                  {{ backupLoading ? '处理中…' : '导出备份' }}
                </button>
                <button class="dm-backup-btn dm-backup-btn-ghost" :disabled="backupLoading" @click="triggerLocalRestorePicker">
                  从备份恢复
                </button>
                <input ref="backupInputEl" type="file" accept=".zip" hidden @change="handleRestoreBackupFile" />
              </div>
            </div>
            <div v-if="backupMsg" class="dm-msg" :class="backupMsgType">{{ backupMsg }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- ── 历史记录中心 ──────────────────────────────────── -->
    <div v-if="historyCenterVisible" class="gh-overlay" @click.self="closeHistoryCenter">
      <aside class="gh-panel">
        <div class="gh-head">
          <div class="gh-head-left">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
            <h3>历史记录中心</h3>
            <span class="gh-badge">{{ zaigongHistory.length + budgetHistory.length }}</span>
          </div>
          <button class="gh-close" @click="closeHistoryCenter">×</button>
        </div>
        <div class="gh-tabs">
          <button :class="{ active: historyTab === 'all' }" @click="historyTab = 'all'">全部</button>
          <button :class="{ active: historyTab === 'zaigong' }" @click="historyTab = 'zaigong'">在建工程</button>
          <button :class="{ active: historyTab === 'budget' }" @click="historyTab = 'budget'">预算立项</button>
          <button :class="{ active: historyTab === 'trend' }" @click="historyTab = 'trend'">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            趋势图
          </button>
        </div>
        <div v-if="historyCenterLoading" class="gh-empty"><p>正在读取历史记录…</p></div>
        <div v-else-if="historyTab === 'trend'" class="gh-trend">
          <div v-if="!trendPoints" class="gh-empty">在建工程数据不足，上传至少 2 次后可查看趋势图。</div>
          <template v-else>
            <div class="gh-trend-head">
              <h4>在建工程指标趋势</h4>
              <div class="gh-legend">
                <span><span class="gh-dot" style="background:var(--accent)"></span>支出进度</span>
                <span><span class="gh-dot" style="background:var(--warn)"></span>转固率</span>
                <span style="font-size:11px;color:var(--ink-4)">— 60% 参考线</span>
              </div>
            </div>
            <svg class="gh-svg" viewBox="0 0 560 270" preserveAspectRatio="xMidYMid meet">
              <g v-for="tick in trendPoints.yTicks" :key="tick.label">
                <line :x1="48" :y1="tick.y" :x2="545" :y2="tick.y" stroke="#807A6C" stroke-opacity="0.15" stroke-width="1"/>
                <text :x="42" :y="tick.y + 4" text-anchor="end" font-size="10" fill="#807A6C" opacity="0.7">{{ tick.label }}</text>
              </g>
              <line :x1="48" :y1="trendPoints.refY60" :x2="545" :y2="trendPoints.refY60" stroke="#B8842C" stroke-opacity="0.4" stroke-width="1" stroke-dasharray="5 4"/>
              <line x1="48" y1="215" x2="545" y2="215" stroke="#807A6C" stroke-opacity="0.2" stroke-width="1"/>
              <polyline :points="trendPoints.progressPolyline" fill="none" stroke="#C96442" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
              <polyline :points="trendPoints.ratePolyline" fill="none" stroke="#B8842C" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
              <g v-for="(p, i) in trendPoints.progressPoints" :key="'cp'+i">
                <title>{{ trendPoints.labels[i].text }}｜支出进度 {{ p.v }}%</title>
                <circle :cx="p.x" :cy="p.y" r="4.5" fill="#C96442" stroke="#fff" stroke-width="1.5"/>
                <text v-if="trendPoints.showLabels" :x="p.x" :y="p.y - 9" text-anchor="middle" font-size="9" fill="#C96442">{{ p.v }}%</text>
              </g>
              <g v-for="(p, i) in trendPoints.ratePoints" :key="'rp'+i">
                <title>{{ trendPoints.labels[i].text }}｜转固率 {{ p.v }}%</title>
                <circle :cx="p.x" :cy="p.y" r="4.5" fill="#B8842C" stroke="#fff" stroke-width="1.5"/>
                <text v-if="trendPoints.showLabels" :x="p.x" :y="p.y - 9" text-anchor="middle" font-size="9" fill="#B8842C">{{ p.v }}%</text>
              </g>
              <text v-for="label in trendPoints.labels" :key="'xl'+label.x" :x="label.x" y="220" text-anchor="end" :transform="`rotate(-35, ${label.x}, 220)`" font-size="10" fill="#807A6C">{{ label.text }}</text>
            </svg>
          </template>
        </div>
        <div v-else class="gh-body">
          <section v-for="section in historySections" :key="section.key" class="gh-section">
            <div class="gh-section-head">
              <div class="gh-sec-left">
                <h4>{{ section.title }}</h4>
                <span class="gh-count">{{ section.records.length }}</span>
              </div>
              <button v-if="(section.key === 'zaigong' && zaigongSnapshotLabel) || (section.key === 'budget' && budgetSnapshotLabel)" class="gh-restore" @click="restoreAndGoLatest(section.key)">↩ 返回最新</button>
            </div>
            <div v-if="section.records.length === 0" class="gh-empty compact"><p>暂无记录</p></div>
            <div v-else class="gh-card-list">
              <button v-for="record in section.records" :key="`${section.key}-${record.id}`" class="gh-card" @click="section.key === 'zaigong' ? openZaigongSnapshotAndNav(record.id) : openBudgetSnapshotAndNav(record.id)">
                <div class="ghc-top">
                  <strong class="ghc-name">{{ record.source_filename }}</strong>
                  <span class="ghc-id">#{{ record.id }}</span>
                </div>
                <div class="ghc-chips">
                  <span class="ghc-chip">{{ formatHistoryTime(record.uploaded_at) }}</span>
                  <span v-if="section.key === 'zaigong' && record.file_date" class="ghc-chip">{{ formatFileDate(record.file_date) }}</span>
                  <span v-if="section.key === 'zaigong' && record.target_value" class="ghc-chip">目标 {{ record.target_value }} 万</span>
                </div>
                <div v-if="section.key === 'zaigong' && record.metrics && record.metrics.progress_pct != null" class="ghc-kpis">
                  <span class="ghc-kpi"><em>支出进度</em><b>{{ (record.metrics.progress_pct || 0).toFixed(1) }}%</b></span>
                  <span class="ghc-sep"></span>
                  <span class="ghc-kpi"><em>转固率</em><b>{{ ((record.metrics.total_rate || 0) * 100).toFixed(1) }}%</b></span>
                  <span class="ghc-sep"></span>
                  <span class="ghc-kpi"><em>资本支出</em><b>{{ (record.metrics.total_current || 0).toFixed(0) }} 万</b></span>
                </div>
                <div class="ghc-actions" @click.stop>
                  <button class="ghc-slot" :class="{ active: isSelectedForCompare(section.key, 'left', record.id) }" @click.stop="selectCompareRecord(section.key, 'left', record)">A</button>
                  <button class="ghc-slot" :class="{ active: isSelectedForCompare(section.key, 'right', record.id) }" @click.stop="selectCompareRecord(section.key, 'right', record)">B</button>
                </div>
              </button>
            </div>
            <div v-if="section.key === 'zaigong'" class="gh-compare">
              <div class="ghcmp-head">
                <h5>历史对比</h5>
                <span>{{ getRecordDateLabel('zaigong', zaigongCompareSelection.left) }} vs {{ getRecordDateLabel('zaigong', zaigongCompareSelection.right) }}</span>
              </div>
              <div v-if="zaigongCompareResult" class="ghcmp-grid">
                <div class="ghcmp-card"><span>资本性支出</span><strong>{{ zaigongCompareResult.capitalCurrent.toFixed(2) }} 万</strong><p>{{ zaigongCompareResult.capitalDiff >= 0 ? '+' : '' }}{{ zaigongCompareResult.capitalDiff.toFixed(2) }} 万，完成率 {{ zaigongCompareResult.progressDiff >= 0 ? '+' : '' }}{{ zaigongCompareResult.progressDiff.toFixed(1) }} pct</p></div>
                <div class="ghcmp-card"><span>转固率</span><strong>{{ (zaigongCompareResult.rateCurrent * 100).toFixed(1) }}%</strong><p>变化 {{ zaigongCompareResult.rateDiff >= 0 ? '+' : '' }}{{ zaigongCompareResult.rateDiff.toFixed(1) }} pct</p></div>
              </div>
              <div v-if="zaigongCompareResult" class="ghcmp-table">
                <div class="ghcmp-table-head">管理员推进 Top 5</div>
                <table><thead><tr><th>管理员</th><th>当前</th><th>变化</th></tr></thead>
                  <tbody><tr v-for="item in zaigongCompareResult.top5" :key="item.name"><td>{{ item.name }}</td><td>{{ item.current.toFixed(2) }}</td><td :class="item.diff >= 0 ? 'delta-up' : 'delta-down'">{{ item.diff >= 0 ? '+' : '' }}{{ item.diff.toFixed(2) }}</td></tr></tbody>
                </table>
              </div>
            </div>
            <div v-if="section.key === 'budget'" class="gh-compare">
              <div class="ghcmp-head">
                <h5>历史对比</h5>
                <span>{{ getRecordDateLabel('budget', budgetCompareSelection.left) }} vs {{ getRecordDateLabel('budget', budgetCompareSelection.right) }}</span>
              </div>
              <div v-if="budgetCompareResult" class="ghcmp-grid">
                <div class="ghcmp-card"><span>年度预算</span><strong>{{ budgetCompareResult.budgetCurrent.toFixed(2) }} 万</strong><p>变化 {{ budgetCompareResult.budgetDiff >= 0 ? '+' : '' }}{{ budgetCompareResult.budgetDiff.toFixed(2) }} 万</p></div>
                <div class="ghcmp-card"><span>立项进度</span><strong>{{ (budgetCompareResult.progressCurrent * 100).toFixed(1) }}%</strong><p>变化 {{ budgetCompareResult.progressDiff >= 0 ? '+' : '' }}{{ budgetCompareResult.progressDiff.toFixed(1) }} pct</p></div>
              </div>
              <div v-if="budgetCompareResult" class="ghcmp-table">
                <div class="ghcmp-table-head">专业推进 Top 5</div>
                <table><thead><tr><th>专业</th><th>当前</th><th>变化</th></tr></thead>
                  <tbody><tr v-for="item in budgetCompareResult.top5" :key="item.name"><td>{{ item.name }}</td><td>{{ (item.currentProgress * 100).toFixed(1) }}%</td><td :class="item.diff >= 0 ? 'delta-up' : 'delta-down'">{{ item.diff >= 0 ? '+' : '' }}{{ item.diff.toFixed(1) }} pct</td></tr></tbody>
                </table>
              </div>
            </div>
          </section>
        </div>
      </aside>
    </div>

    <!-- ── 通知设置弹窗 ──────────────────────────────────── -->
    <div v-if="notifyModalVisible" class="notify-overlay" @click.self="notifyModalVisible = false">
      <div class="notify-modal">
        <div class="notify-modal-header">
          <h3>通知设置</h3>
          <button class="modal-close" @click="notifyModalVisible = false">×</button>
        </div>
        <div class="notify-modal-body">
          <div class="notify-status-row">
            <span class="notify-status-label">当前状态：</span>
            <span v-if="notifyConfigured" class="notify-badge configured">已配置</span>
            <span v-else class="notify-badge unconfigured">未配置</span>
            <span v-if="notifyConfigured" class="notify-masked">{{ notifyMaskedUrl }}</span>
            <button v-if="notifyConfigured" class="notify-clear-btn" @click="clearNotify">清除</button>
          </div>
          <div class="notify-field">
            <label>推送平台</label>
            <select v-model="notifyProvider" class="notify-input notify-select">
              <option value="wework">企业微信</option>
              <option value="feishu">飞书</option>
              <option value="quantum">中国电信量子密信</option>
            </select>
          </div>
          <div class="notify-field">
            <label>Webhook URL</label>
            <input v-model="notifyWebhookInput" type="text" :placeholder="notifyProvider === 'quantum' ? '量子密信群机器人 Webhook URL' : (notifyProvider === 'feishu' ? '飞书 Webhook URL' : '企业微信 Webhook URL')" class="notify-input" />
            <p class="notify-hint">飞书：添加自定义机器人 → 复制 Webhook<br>企业微信：群聊 → 添加群机器人 → 复制 Webhook<br>量子密信：群聊设置 → 群机器人 → 添加机器人 → 复制 Webhook URL</p>
          </div>
          <div class="notify-field notify-toggle-row">
            <label>上传后自动推送</label>
            <label class="toggle-switch"><input type="checkbox" v-model="notifyAutoPush" /><span class="toggle-slider"></span></label>
          </div>
          <div v-if="notifyMsg" :class="['notify-msg', notifyMsgType]">{{ notifyMsg }}</div>
          <div class="notify-actions">
            <button class="notify-btn-test" :disabled="notifyTesting" @click="testNotify">{{ notifyTesting ? '发送中…' : '发送测试消息' }}</button>
            <button class="notify-btn-save" :disabled="notifySaving" @click="saveNotify">{{ notifySaving ? '保存中…' : '保存配置' }}</button>
          </div>
        </div>
      </div>
    </div>

  </div>
</template>

<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&display=swap');

/* ── App shell: sidebar + canvas ── */
#app { min-height: 100vh; display: grid; grid-template-columns: 232px 1fr; }
.app-shell { display: contents; }
.app-shell.presentation-mode { display: block; }
.app-shell.presentation-mode .app-canvas { padding: 0; min-height: 100vh; background: #07111f; }

/* ── Sidebar ── */
.app-sidebar { position: sticky; top: 0; height: 100vh; display: flex; flex-direction: column; background: var(--paper-2); border-right: 1px solid var(--line); padding: 24px 18px; overflow-y: auto; z-index: 10; }
.sidebar-brand { display: flex; align-items: center; gap: 10px; padding: 0 6px; margin-bottom: 20px; }
.brand-mark { width: 28px; height: 28px; border-radius: 7px; background: var(--accent); color: #fff; font-family: var(--font-mono); font-size: 10px; font-weight: 500; letter-spacing: 0.05em; display: grid; place-items: center; flex-shrink: 0; }
.brand-name { font-size: 13px; font-weight: 500; color: var(--ink); letter-spacing: -0.005em; line-height: 1.2; }
.brand-sub { display: block; font-size: 11px; color: var(--ink-3); margin-top: 2px; font-weight: 400; }
.sidebar-nav { flex: 1; display: flex; flex-direction: column; gap: 28px; }
.side-section { display: flex; flex-direction: column; gap: 1px; }
.side-label { font-size: 10.5px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-4); padding: 0 8px 6px; }
.side-link { display: flex; align-items: center; gap: 10px; padding: 7px 8px; border-radius: var(--r-md); font-size: 13px; color: var(--ink-2); cursor: pointer; user-select: none; transition: background 0.12s, color 0.12s; }
button.side-link { border: 0; background: transparent; font-family: inherit; line-height: inherit; }
.side-link:hover:not(.disabled) { background: rgba(31,29,24,0.04); color: var(--ink); }
.side-link.active { background: rgba(31,29,24,0.06); color: var(--ink); font-weight: 500; }
.side-link.disabled { opacity: 0.4; cursor: default; }
.side-icn { width: 14px; height: 14px; flex-shrink: 0; opacity: 0.7; }
.side-link.active .side-icn { opacity: 1; }
.side-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent); margin-left: auto; flex-shrink: 0; }
.side-dot.ok { background: var(--ok); }
.side-wip { margin-left: auto; font-size: 10px; color: var(--ink-4); font-weight: 500; }
.side-badge-dot { width: 6px; height: 6px; border-radius: 50%; margin-left: auto; flex-shrink: 0; }
.side-badge-dot.ok { background: var(--ok); }
.sidebar-foot { margin-top: auto; padding-top: 14px; border-top: 1px solid var(--line); font-size: 11px; color: var(--ink-3); display: flex; flex-direction: column; gap: 4px; }
.sidebar-foot > strong { font-size: 12px; color: var(--ink-2); font-weight: 500; }
.side-version { color: var(--ink-4); margin-bottom: 4px; }

/* ── Canvas ── */
.app-canvas { min-width: 0; background: var(--paper); min-height: 100vh; overflow-y: auto; }

/* ── 数据管理面板 ── */
.dm-overlay { position: fixed; inset: 0; background: rgba(31,29,24,0.45); z-index: 1000; display: flex; align-items: center; justify-content: center; padding: 32px; }
.dm-panel { background: var(--paper); border: 1px solid var(--line-2); border-radius: var(--r-xl); width: min(760px, 100%); box-shadow: var(--shadow-pop); max-height: 90vh; display: flex; flex-direction: column; overflow: hidden; }
.dm-head { display: flex; align-items: flex-start; justify-content: space-between; padding: 20px 24px 16px; border-bottom: 1px solid var(--line); }
.dm-eyebrow { font-size: 10.5px; font-family: var(--font-mono); color: var(--ink-3); letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 4px; }
.dm-title { font-size: 16px; font-weight: 600; color: var(--ink); margin: 0; }
.dm-body { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; padding: 20px 24px 24px; overflow-y: auto; }
.dm-card-header-r { display: flex; align-items: center; gap: 8px; }
.dm-analyze-btn { padding: 4px 10px; border-radius: var(--r-sm); background: var(--ink); color: var(--paper); font-size: 12px; font-weight: 500; border: none; cursor: pointer; transition: background 0.15s; white-space: nowrap; }
.dm-analyze-btn:hover:not(:disabled) { background: var(--accent); }
.dm-analyze-btn:disabled { opacity: 0.35; cursor: not-allowed; }
.dm-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); padding: 18px; display: flex; flex-direction: column; gap: 12px; }
.dm-card-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.dm-card-title { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 500; color: var(--ink); }
.dm-card-icon { display: inline-flex; align-items: center; justify-content: center; width: 18px; height: 18px; border-radius: 50%; background: var(--accent); color: #fff; font-size: 10px; font-weight: 700; flex-shrink: 0; }
.dm-status { font-size: 11px; font-weight: 500; padding: 2px 8px; border-radius: 99px; }
.dm-status.status-ok { background: var(--ok-soft, #d1fae5); color: var(--ok); }
.dm-status.status-none { background: var(--paper-2); color: var(--ink-3); }
.dm-freshness { font-size: 11.5px; font-family: var(--font-mono); padding: 6px 10px; border-radius: var(--r-md); min-height: 30px; display: flex; align-items: center; box-sizing: border-box; }
.dm-freshness.stale-ok { background: var(--ok-soft, #d1fae5); color: var(--ok); }
.dm-freshness.stale-warn { background: var(--warn-soft); color: #92400e; }
.dm-freshness.stale-bad { background: var(--bad-soft); color: var(--bad); }
.dm-freshness.stale-none { background: var(--paper-2, var(--surface-2)); color: var(--ink-4); }
.dm-target-row { display: flex; align-items: center; gap: 8px; min-height: 36px; }
.dm-target-label { font-size: 12px; color: var(--ink-3); white-space: nowrap; flex-shrink: 0; min-width: 7.5em; }
.dm-target-input-wrap { display: flex; align-items: center; gap: 6px; border: 1px solid var(--line-2); border-radius: var(--r-md); padding: 5px 10px; background: var(--paper); flex: 1; }
.dm-target-input-wrap input { border: none; outline: none; background: transparent; font-size: 14px; color: var(--ink); width: 100%; font-variant-numeric: tabular-nums; }
.dm-target-unit { font-size: 12px; color: var(--ink-3); white-space: nowrap; }
.dm-zone { border: 1.5px dashed var(--line-2); border-radius: var(--r-md); padding: 16px; display: flex; align-items: center; justify-content: center; gap: 10px; cursor: pointer; font-size: 12.5px; color: var(--ink-3); transition: border-color 0.15s, background 0.15s; min-height: 72px; text-align: center; flex-wrap: wrap; }
.dm-zone:hover { border-color: var(--accent); background: var(--surface-2); color: var(--ink-2); }
.dm-zone em { color: var(--accent); font-style: normal; text-decoration: underline; text-underline-offset: 2px; }
.dm-zone-name { font-size: 12.5px; color: var(--ink); font-weight: 500; word-break: break-all; }
.dm-zone-change { font-size: 11.5px; color: var(--accent); cursor: pointer; white-space: nowrap; text-decoration: underline; text-underline-offset: 2px; }
.dm-msg { font-size: 12px; padding: 6px 10px; border-radius: var(--r-sm); }
.dm-msg.success { background: var(--ok-soft, #d1fae5); color: var(--ok); }
.dm-msg.error { background: var(--bad-soft); color: var(--bad); }
.dm-msg.info { background: var(--surface-2); color: var(--ink-3); }
.dm-upload-btn { padding: 8px 14px; border-radius: var(--r-md); background: var(--accent); color: #fff; font-size: 13px; font-weight: 500; border: none; cursor: pointer; width: 100%; transition: opacity 0.15s; }
.dm-upload-btn:hover:not(:disabled) { opacity: 0.88; }
.dm-upload-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.modal-close { background: none; border: none; font-size: 18px; color: var(--ink-4); cursor: pointer; line-height: 1; padding: 0 4px; }

/* ── Backup bar: full-width footer under the 2-col upload grid ── */
.dm-backup-card {
  grid-column: 1 / -1;
  padding: 14px 16px;
  background: var(--paper);
  border-style: dashed;
}
.dm-backup-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px 20px;
  flex-wrap: wrap;
}
.dm-backup-left {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  flex: 1;
}
.dm-backup-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.dm-backup-hint {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.45;
  color: var(--ink-3);
}
.dm-backup-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.dm-backup-chip {
  display: inline-flex;
  align-items: center;
  padding: 3px 8px;
  border-radius: 99px;
  background: var(--surface-2, var(--paper-2));
  border: 1px solid var(--line);
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--ink-2);
  white-space: nowrap;
}
.dm-backup-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  flex-shrink: 0;
}
.dm-backup-btn {
  padding: 7px 14px;
  border-radius: var(--r-md);
  font-size: 12.5px;
  font-weight: 500;
  border: none;
  cursor: pointer;
  white-space: nowrap;
  transition: opacity 0.15s, background 0.15s;
}
.dm-backup-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.dm-backup-btn-primary {
  background: var(--accent);
  color: #fff;
}
.dm-backup-btn-primary:hover:not(:disabled) { opacity: 0.88; }
.dm-backup-btn-ghost {
  background: transparent;
  color: var(--ink-2);
  border: 1px solid var(--line-2);
}
.dm-backup-btn-ghost:hover:not(:disabled) {
  border-color: var(--ink-3);
  color: var(--ink);
}
.gh-snapshot-note {
  margin: 0 16px 10px;
  font-size: 11px;
  line-height: 1.45;
  color: var(--ink-4);
}

/* ── History center overlay ── */
.gh-overlay { position: fixed; inset: 0; z-index: 1200; display: flex; justify-content: flex-end; background: rgba(31,29,24,0.4); backdrop-filter: blur(4px); }
.gh-panel { width: min(600px, 100%); height: 100%; background: var(--surface); border-left: 1px solid var(--line); box-shadow: -8px 0 40px rgba(31,29,24,0.08); display: flex; flex-direction: column; overflow: hidden; }
.gh-head { display: flex; align-items: center; justify-content: space-between; padding: 16px 20px; border-bottom: 1px solid var(--line); flex-shrink: 0; }
.gh-head-left { display: flex; align-items: center; gap: 8px; color: var(--ink-3); }
.gh-head-left h3 { margin: 0; font-size: 15px; font-weight: 600; color: var(--ink); }
.gh-badge { padding: 1px 7px; border-radius: 999px; background: var(--paper-2); color: var(--ink-3); font-size: 11px; font-weight: 600; font-family: var(--font-mono); }
.gh-close { width: 28px; height: 28px; border-radius: var(--r-md); border: 1px solid var(--line); background: transparent; color: var(--ink-3); font-size: 16px; cursor: pointer; display: flex; align-items: center; justify-content: center; transition: 0.12s; }
.gh-close:hover { background: var(--paper-2); color: var(--ink); }
.gh-tabs { display: flex; gap: 2px; padding: 8px 12px; border-bottom: 1px solid var(--line); flex-shrink: 0; }
.gh-tabs button { height: 28px; padding: 0 12px; border-radius: var(--r-md); border: none; background: transparent; color: var(--ink-3); font: inherit; font-size: 12.5px; cursor: pointer; display: flex; align-items: center; gap: 4px; transition: 0.12s; }
.gh-tabs button:hover:not(.active) { background: var(--paper-2); color: var(--ink); }
.gh-tabs button.active { background: var(--ink); color: var(--surface); }
.gh-body { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 20px; }
.gh-empty { display: flex; align-items: center; justify-content: center; padding: 48px 20px; color: var(--ink-4); font-size: 13px; }
.gh-empty.compact { padding: 20px; }
.gh-trend { flex: 1; overflow-y: auto; padding: 16px; }
.gh-trend-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.gh-trend-head h4 { font-size: 13px; font-weight: 600; color: var(--ink); margin: 0; }
.gh-legend { display: flex; align-items: center; gap: 12px; font-size: 11.5px; color: var(--ink-3); }
.gh-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 4px; }
.gh-svg { width: 100%; height: auto; display: block; overflow: visible; }
.gh-section { display: flex; flex-direction: column; gap: 10px; }
.gh-section-head { display: flex; align-items: center; justify-content: space-between; }
.gh-sec-left { display: flex; align-items: center; gap: 8px; }
.gh-sec-left h4 { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.07em; color: var(--ink-3); margin: 0; }
.gh-count { height: 16px; padding: 0 5px; border-radius: 999px; background: var(--paper-2); color: var(--ink-4); font-size: 10.5px; font-weight: 600; display: flex; align-items: center; font-family: var(--font-mono); }
.gh-restore { font-size: 11.5px; color: var(--accent); background: none; border: none; cursor: pointer; padding: 0; }
.gh-restore:hover { text-decoration: underline; }
.gh-card-list { display: flex; flex-direction: column; gap: 6px; }
.gh-card { display: flex; flex-direction: column; gap: 6px; width: 100%; text-align: left; padding: 10px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); cursor: pointer; transition: 0.12s; }
.gh-card:hover { border-color: var(--line-2); box-shadow: var(--shadow-card); }
.ghc-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.ghc-name { font-size: 12.5px; font-weight: 500; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ghc-id { font-size: 10.5px; color: var(--ink-4); font-family: var(--font-mono); flex-shrink: 0; }
.ghc-chips { display: flex; gap: 4px; flex-wrap: wrap; }
.ghc-chip { font-size: 10.5px; padding: 1px 6px; border-radius: 4px; background: var(--paper-2); color: var(--ink-3); font-family: var(--font-mono); }
.ghc-kpis { display: flex; align-items: center; gap: 6px; padding-top: 4px; border-top: 1px dashed var(--line); }
.ghc-kpi { display: flex; align-items: center; gap: 4px; font-size: 11.5px; }
.ghc-kpi em { color: var(--ink-4); font-style: normal; font-size: 10.5px; }
.ghc-kpi b { color: var(--ink); font-weight: 600; font-family: var(--font-mono); }
.ghc-sep { width: 1px; height: 10px; background: var(--line); }
.ghc-actions { display: flex; gap: 4px; }
.ghc-slot { height: 20px; min-width: 24px; padding: 0 6px; border-radius: 4px; border: 1px solid var(--line); background: var(--paper-2); color: var(--ink-4); font-size: 10.5px; font-weight: 700; cursor: pointer; transition: 0.12s; }
.ghc-slot.active { background: var(--ink); color: var(--surface); border-color: var(--ink); }
.gh-compare { padding: 12px; background: var(--paper-2); border: 1px solid var(--line); border-radius: var(--r-lg); display: flex; flex-direction: column; gap: 10px; }
.ghcmp-head { display: flex; align-items: center; gap: 8px; }
.ghcmp-head h5 { font-size: 12px; font-weight: 600; color: var(--ink); margin: 0; }
.ghcmp-head span { font-size: 11px; color: var(--ink-4); }
.ghcmp-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.ghcmp-card { padding: 10px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md); display: flex; flex-direction: column; gap: 2px; }
.ghcmp-card span { font-size: 11px; color: var(--ink-4); }
.ghcmp-card strong { font-size: 14px; font-weight: 600; color: var(--ink); font-family: var(--font-mono); }
.ghcmp-card p { font-size: 11px; color: var(--ink-3); margin: 0; }
.ghcmp-table { display: flex; flex-direction: column; gap: 4px; }
.ghcmp-table-head { font-size: 11px; font-weight: 600; color: var(--ink-3); }
.ghcmp-table table { width: 100%; border-collapse: collapse; font-size: 12px; }
.ghcmp-table th { text-align: left; padding: 4px 6px; color: var(--ink-4); font-weight: 500; }
.ghcmp-table td { padding: 4px 6px; border-bottom: 1px solid var(--line); color: var(--ink-2); }
.delta-up { color: var(--ok); font-weight: 600; }
.delta-down { color: var(--bad); font-weight: 600; }

/* ── Notify modal ── */
.notify-overlay { position: fixed; inset: 0; background: rgba(31,29,24,0.4); backdrop-filter: blur(4px); z-index: 2000; display: flex; align-items: center; justify-content: center; }
.notify-modal { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-xl); width: 480px; max-width: 95vw; box-shadow: var(--shadow-pop); }
.notify-modal-header { display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; border-bottom: 1px solid var(--line); }
.notify-modal-header h3 { margin: 0; font-size: 14px; font-weight: 600; color: var(--ink); }
.notify-modal-header .modal-close { background: none; border: none; font-size: 18px; color: var(--ink-4); cursor: pointer; line-height: 1; padding: 0 4px; }
.notify-modal-body { padding: 18px; display: flex; flex-direction: column; gap: 14px; }
.notify-status-row { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--ink-3); }
.notify-badge { font-size: 10.5px; font-weight: 600; padding: 2px 7px; border-radius: 20px; }
.notify-badge.configured { background: var(--ok-soft); color: var(--ok); }
.notify-badge.unconfigured { background: var(--paper-2); color: var(--ink-4); }
.notify-masked { font-size: 11.5px; color: var(--ink-4); font-family: var(--font-mono); flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.notify-clear-btn { font-size: 11.5px; padding: 2px 9px; border: 1px solid var(--bad-soft); border-radius: 4px; background: transparent; color: var(--bad); cursor: pointer; flex-shrink: 0; }
.notify-clear-btn:hover { background: var(--bad-soft); }
.notify-field { display: flex; flex-direction: column; gap: 6px; }
.notify-field label { font-size: 12.5px; font-weight: 600; color: var(--ink-2); }
.notify-input { width: 100%; padding: 7px 10px; font-size: 12.5px; border: 1px solid var(--line-2); border-radius: var(--r-md); outline: none; color: var(--ink); background: var(--surface); }
.notify-input:focus { border-color: var(--accent); }
.notify-select { appearance: auto; }
.notify-hint { margin: 0; font-size: 11px; color: var(--ink-4); line-height: 1.5; }
.notify-toggle-row { flex-direction: row !important; align-items: center; justify-content: space-between; }
.toggle-switch { position: relative; display: inline-block; width: 36px; height: 20px; cursor: pointer; }
.toggle-switch input { opacity: 0; width: 0; height: 0; }
.toggle-slider { position: absolute; inset: 0; background: var(--line-2); border-radius: 20px; transition: background 0.2s; }
.toggle-slider::before { content: ''; position: absolute; width: 14px; height: 14px; left: 3px; top: 3px; background: #fff; border-radius: 50%; transition: transform 0.2s; }
.toggle-switch input:checked + .toggle-slider { background: var(--accent); }
.toggle-switch input:checked + .toggle-slider::before { transform: translateX(16px); }
.notify-msg { font-size: 12.5px; padding: 7px 11px; border-radius: var(--r-md); }
.notify-msg.success { background: var(--ok-soft); color: var(--ok); }
.notify-msg.error { background: var(--bad-soft); color: var(--bad); }
.notify-actions { display: flex; gap: 8px; justify-content: flex-end; }
.notify-btn-test { padding: 6px 14px; font-size: 12.5px; border: 1px solid var(--line-2); border-radius: var(--r-md); background: var(--surface); color: var(--ink-2); cursor: pointer; font-weight: 500; font-family: inherit; }
.notify-btn-test:hover:not(:disabled) { background: var(--paper-2); }
.notify-btn-save { padding: 6px 18px; font-size: 12.5px; border: none; border-radius: var(--r-md); background: var(--ink); color: var(--surface); cursor: pointer; font-weight: 600; font-family: inherit; }
.notify-btn-save:hover:not(:disabled) { background: var(--ink-2); }
.notify-btn-test:disabled, .notify-btn-save:disabled { opacity: 0.45; cursor: not-allowed; }

/* ── 嵌入模式（DSH 侧栏面板）：左侧栏 → 顶部导航条 ──
   版式：左边杂志式页面标签（选中项一条强调色短横落在分隔线上），右边收拢的工具区。
   面板顶栏已经有应用名和状态，这里不再重复品牌块。 */
html.dsh-embedded,
html.dsh-embedded body { height: 100%; overflow: hidden; }
html.dsh-embedded #app {
  height: 100vh;
  min-height: 0;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr);
}

/* 导航条本体：与内容同底色，只留一条细线，克制不加重 */
html.dsh-embedded .app-sidebar {
  position: relative;
  top: auto;
  box-sizing: border-box;
  height: 42px;
  display: flex;
  flex-direction: row;
  align-items: center;
  padding: 0 18px;
  overflow-x: auto;
  overflow-y: hidden;
  background: var(--paper);
  border-right: 0;
  border-bottom: 1px solid var(--line);
  scrollbar-width: none;
}
html.dsh-embedded .app-sidebar::-webkit-scrollbar { display: none; }
html.dsh-embedded .sidebar-brand { display: none; }
html.dsh-embedded .sidebar-foot { display: none; }

html.dsh-embedded .sidebar-nav {
  flex: 1 1 auto;
  display: flex;
  flex-direction: row;
  align-items: stretch;
  align-self: stretch;
  gap: 0;
  min-width: 0;
}
html.dsh-embedded .side-section { display: flex; flex-direction: row; align-items: stretch; }
html.dsh-embedded .side-label { display: none; }

/* 页面标签 */
html.dsh-embedded .side-section[data-group='nav'] { flex: 0 0 auto; gap: 2px; }
html.dsh-embedded .side-section[data-group='nav'] .side-link {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 12px;
  border-radius: 0;
  font-size: 13px;
  color: var(--ink-2);
  white-space: nowrap;
}
html.dsh-embedded .side-section[data-group='nav'] .side-link:hover:not(.disabled) {
  background: var(--paper-2);
  color: var(--ink);
}
html.dsh-embedded .side-section[data-group='nav'] .side-link.active {
  background: transparent;
  color: var(--ink);
  font-weight: 600;
}
html.dsh-embedded .side-section[data-group='nav'] .side-link.active::after {
  content: '';
  position: absolute;
  left: 12px;
  right: 12px;
  bottom: 0;
  height: 2px;
  border-radius: 1px;
  background: var(--accent);
}
html.dsh-embedded .side-section[data-group='nav'] .side-icn { opacity: 0.6; }
html.dsh-embedded .side-section[data-group='nav'] .side-link:hover .side-icn,
html.dsh-embedded .side-section[data-group='nav'] .side-link.active .side-icn { opacity: 1; }

/* 工具：靠右收拢，保留「工具」小标题作为分区标记 */
html.dsh-embedded .side-section[data-group='tools'] {
  margin-left: auto;
  align-items: center;
  gap: 0;
  padding-left: 16px;
  border-left: 1px solid var(--line);
}
html.dsh-embedded .side-section[data-group='tools'] .side-link {
  padding: 4px 7px;
  border-radius: 5px;
  gap: 5px;
  font-size: 11.5px;
  color: var(--ink-3);
  white-space: nowrap;
}
html.dsh-embedded .side-section[data-group='tools'] .side-link:hover:not(.disabled) {
  background: var(--paper-2);
  color: var(--ink-2);
}
html.dsh-embedded .side-section[data-group='tools'] .side-wip { display: none; }
html.dsh-embedded .side-dot,
html.dsh-embedded .side-badge-dot { margin-left: 1px; }
html.dsh-embedded .side-section[data-group='tools'] .side-icn { width: 13px; height: 13px; opacity: 0.75; }
html.dsh-embedded .side-section[data-group='tools'] .side-link:hover:not(.disabled) .side-icn { opacity: 1; }

html.dsh-embedded .app-canvas { min-height: 0; }

/* 中等宽度：工具只留图标，靠 title 兜底识别 */
@media (max-width: 1120px) {
  html.dsh-embedded .side-section[data-group='tools'] .side-link > span:not(.side-dot):not(.side-badge-dot):not(.side-wip) { display: none; }
  html.dsh-embedded .side-section[data-group='tools'] .side-link { padding: 6px 7px; }
  html.dsh-embedded .side-section[data-group='tools'] { padding-left: 12px; }
}
/* 窄窗口：标签更紧凑，仍保留文字 */
@media (max-width: 920px) {
  html.dsh-embedded .side-section[data-group='nav'] .side-link { padding: 0 8px; gap: 5px; font-size: 12px; }
  html.dsh-embedded .side-section[data-group='nav'] .side-link.active::after { left: 8px; right: 8px; }
}
</style>
