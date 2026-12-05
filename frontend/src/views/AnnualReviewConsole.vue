<template>
  <section class="page annual-console" data-module="annual-review-console">
    <header class="page-head">
      <div>
        <h2>年报统计引用 · 外部核对发布台</h2>
        <p class="page-desc">
          以可查证的年报统计引用锁定设备轮次：同一轮记录复算合格/不合格/异常分组；
          外部核对的培训页签页可接续、可跨轮次转移并取得不同口径时点补审；发布即冻结来源与数值。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="console-refresh" type="button" :disabled="busy !== ''" @click="load">刷新状态</button>
        <button class="btn primary" data-testid="run-scenario" type="button" :disabled="busy !== ''" @click="runGuidedScenario">
          {{ busy === 'scenario' ? '推进中…' : '一键推进完整核对发布场景' }}
        </button>
      </div>
    </header>

    <p v-if="state === 'loading'" role="status">正在加载年报核对工作流…</p>
    <p v-else-if="state === 'error'" role="alert" class="error-text">
      工作流状态加载失败。 <button class="btn" type="button" @click="load">重试</button>
    </p>

    <template v-if="state === 'ready' && bundle">
      <div v-if="feedback" :class="['feedback', feedback.kind === 'ok' ? 'feedback-ok' : 'feedback-err']" role="status">
        {{ feedback.text }}
      </div>

      <div class="stat-row">
        <article class="stat-card"><span class="stat-label">设备轮次</span><strong class="stat-value">{{ (bundle.rounds ?? []).length }}</strong></article>
        <article class="stat-card"><span class="stat-label">年报统计引用</span><strong class="stat-value">{{ (bundle.references ?? []).length }}</strong></article>
        <article class="stat-card"><span class="stat-label">外部核对案件</span><strong class="stat-value">{{ (bundle.cases ?? []).length }}</strong></article>
        <article class="stat-card"><span class="stat-label">培训页凭据</span><strong class="stat-value">{{ (bundle.signoffs ?? []).length }}</strong></article>
        <article class="stat-card"><span class="stat-label">补审结果</span><strong class="stat-value">{{ (bundle.supplementary_reviews ?? []).length }}</strong></article>
      </div>

      <!-- 设备轮次与规范分组 -->
      <section class="console-section">
        <h3>设备校准轮次与状态分组（同一轮记录可复算）</h3>
        <p class="section-hint">分组口径全系统唯一：合格 / 不合格 / 待校准 / 已校准 / 已停用；原约定停用设备固定在“已停用”组，不计入合格。</p>
        <div class="round-grid">
          <article v-for="round in (bundle.rounds ?? [])" :key="round.round_id"
                   class="round-card" :data-testid="`round-card-${round.round_id}`">
            <div class="round-head">
              <strong>{{ round.round_id }}</strong>
              <span :class="['kind-badge', `kind-${round.kind}`]">{{ round.kind_label || round.kind }}</span>
            </div>
            <h4>{{ round.title }}</h4>
            <dl class="round-meta">
              <dt>年度</dt><dd>{{ round.year }}</dd>
              <dt>口径时点</dt><dd>{{ round.caliber_time }}</dd>
              <dt>数据来源</dt><dd>{{ sourceLabel(round.source) }} · {{ round.record_count }} 条</dd>
              <dt>批次</dt><dd>{{ round.batch || '—' }}</dd>
            </dl>
            <div class="group-chips">
              <span v-for="g in (round.groups ?? [])" :key="g.key"
                    :data-testid="`round-group-${round.round_id}-${g.key}`"
                    :class="['group-chip', `chip-${g.key}`]">{{ g.label }} {{ g.count }}</span>
              <span class="group-chip chip-abnormal" :data-testid="`round-group-${round.round_id}-abnormal`">异常 {{ round.values?.abnormal ?? 0 }}</span>
            </div>
            <p class="round-note">{{ round.note }}</p>
          </article>
        </div>
      </section>

      <!-- 年报统计引用 -->
      <section class="console-section">
        <h3>年报统计引用（可查证、可复算、发布后冻结）</h3>
        <div class="ref-grid">
          <article v-for="ref in (bundle.references ?? [])" :key="ref.ref_id"
                   class="ref-card" :data-testid="`ref-card-${ref.ref_id}`">
            <div class="round-head">
              <strong class="ref-id">{{ ref.ref_id }}</strong>
              <span :class="['status-badge', ref.status && ref.status.includes('冻结') ? 'badge-frozen' : 'badge-draft']">{{ ref.status }}</span>
            </div>
            <p class="kv"><span>报告：</span>{{ ref.report_year }}（#{{ ref.report_id }}）</p>
            <p class="kv"><span>入引轮次：</span>
              <code :data-testid="`ref-round-${ref.ref_id}`">{{ ref.round_id }}</code> · {{ ref.round_title }}</p>
            <p class="kv"><span>口径时点：</span>{{ ref.caliber_time }}　<span>编制：</span>{{ ref.created_by }}</p>
            <div class="group-chips">
              <span class="group-chip chip-qualified">合格 {{ ref.values?.qualified ?? 0 }}</span>
              <span class="group-chip chip-unqualified">不合格 {{ ref.values?.unqualified ?? 0 }}</span>
              <span class="group-chip chip-pending">待校准 {{ ref.values?.pending ?? 0 }}</span>
              <span class="group-chip chip-decommissioned">已停用 {{ ref.values?.decommissioned ?? 0 }}</span>
              <span class="group-chip chip-abnormal">异常 {{ ref.values?.abnormal ?? 0 }}</span>
            </div>
            <p class="fingerprint" :title="ref.fingerprint">指纹 {{ String(ref.fingerprint ?? '').slice(0, 24) }}…</p>
            <div class="card-actions">
              <button class="btn" type="button" :data-testid="`recompute-ref-${ref.ref_id}`"
                      :disabled="busy === `rec-${ref.ref_id}`" @click="recomputeRef(ref)">
                {{ busy === `rec-${ref.ref_id}` ? '复算中…' : '用同一轮记录复算' }}
              </button>
              <button class="btn primary" type="button" :data-testid="`adopt-ref-${ref.ref_id}`"
                      :disabled="busy !== ''" @click="adoptRef(ref)">采用为发布引用</button>
            </div>
            <div v-if="recomputeResults[ref.ref_id]" :data-testid="`recompute-result-${ref.ref_id}`"
                 :class="['recompute-box', recomputeResults[ref.ref_id].matches ? 'match' : 'mismatch']">
              <strong>{{ recomputeResults[ref.ref_id].matches ? '复算一致 ✓' : '复算不一致 ✗' }}</strong>
              <span>冻结 合格{{ recomputeResults[ref.ref_id].frozen?.qualified }} / 不合格{{ recomputeResults[ref.ref_id].frozen?.unqualified }} / 停用{{ recomputeResults[ref.ref_id].frozen?.decommissioned }} / 异常{{ recomputeResults[ref.ref_id].frozen?.abnormal }}</span>
              <span>复算 合格{{ recomputeResults[ref.ref_id].recomputed?.qualified }} / 不合格{{ recomputeResults[ref.ref_id].recomputed?.unqualified }} / 停用{{ recomputeResults[ref.ref_id].recomputed?.decommissioned }} / 异常{{ recomputeResults[ref.ref_id].recomputed?.abnormal }}</span>
            </div>
          </article>
        </div>
      </section>

      <!-- 外部核对案件 -->
      <section class="console-section">
        <h3>同一稿件的外部管理部门核对（外发 · 签页回签 · 校准更新 · 联合提交）</h3>
        <article v-for="c in (bundle.cases ?? [])" :key="c.case_id"
                 class="case-card" :data-testid="`case-${c.case_id}`">
          <div class="case-head">
            <div>
              <strong class="case-id">{{ c.case_id }}</strong>
              <span class="case-title">　{{ c.report_title }}</span>
            </div>
            <span class="status-badge badge-case" :data-testid="`case-status-${c.case_id}`">{{ c.status }}</span>
          </div>
          <p class="kv"><span>接收方：</span>{{ c.channel }}　<span>约定：</span>{{ c.purpose }}</p>
          <p class="kv"><span>初稿引用：</span><code>{{ c.primary_ref_id }}</code>（轮次 {{ c.round_id }}）</p>

          <div class="case-actions">
            <label class="inline-field">
              校准轮次
              <select :data-testid="`case-round-select-${c.case_id}`" v-model="roundChoice[c.case_id]">
                <option v-for="r in (bundle.rounds ?? []).filter((x: JsonDict) => String(x.year) === '2026')"
                        :key="r.round_id" :value="r.round_id">{{ r.round_id }} · {{ r.kind_label || r.kind }}</option>
              </select>
            </label>
            <label class="inline-field" v-if="(c.signoff_ids ?? []).length">
              培训页签页
              <select v-model="caseSignoffChoice[c.case_id]" :data-testid="`case-signoff-select-${c.case_id}`">
                <option v-for="sid in c.signoff_ids" :key="sid" :value="sid">{{ sid }}</option>
              </select>
            </label>
            <button class="btn" type="button" :data-testid="`sign-return-${c.case_id}`"
                    :disabled="busy !== ''" @click="onSignatureReturn(c)">登记培训页签字回送</button>
            <button class="btn" type="button" :data-testid="`calib-update-${c.case_id}`"
                    :disabled="busy !== ''" @click="onCalibrationUpdate(c)">提交校准更新</button>
            <button class="btn primary" type="button" :data-testid="`joint-submit-${c.case_id}`"
                    :disabled="busy !== ''" @click="onJointSubmit(c)">校准更新＋原回签同时提交</button>
          </div>

          <div class="timeline">
            <h5>核对接续时间线（此前签页如何接续全程留痕）</h5>
            <ol>
              <li v-for="(ev, i) in (c.timeline ?? [])" :key="i" class="timeline-event" :data-testid="`case-event-${c.case_id}-${i}`">
                <time>{{ ev.at }}</time>
                <span class="event-actor">{{ ev.actor }}</span>
                <span class="event-text">{{ ev.text }}</span>
              </li>
            </ol>
          </div>

          <div v-if="(c.joint_submissions ?? []).length" class="joint-list">
            <h5>联合提交记录</h5>
            <p v-for="j in c.joint_submissions" :key="j.joint_id" class="joint-row" :data-testid="`joint-${j.joint_id}`">
              <code>{{ j.joint_id }}</code> · {{ j.submitted_at }} · 同时含：{{ (j.items ?? []).join(' + ') }} · 轮次 {{ j.round_id }} · 引用 {{ j.ref_id }} · 签页 {{ j.signoff_id }}
            </p>
          </div>
        </article>
      </section>

      <!-- 培训页凭据转移与补审 -->
      <section class="console-section">
        <h3>管理部门已核对培训页：凭据转移与不同口径时点补审</h3>
        <div class="signoff-grid">
          <article v-for="s in (bundle.signoffs ?? [])" :key="s.signoff_id"
                   class="signoff-card" :data-testid="`signoff-${s.signoff_id}`">
            <div class="round-head">
              <strong>{{ s.signoff_id }}</strong>
              <span :class="['status-badge', s.transfer ? 'badge-frozen' : 'badge-draft']"
                    :data-testid="`signoff-status-${s.signoff_id}`">{{ s.status }}｜{{ s.continuation_status }}</span>
            </div>
            <p class="kv"><span>培训：</span>{{ s.training_topic }}（#{{ s.training_id }}，{{ s.training_date }}）</p>
            <p class="kv"><span>培训页：</span>{{ s.page_title }} <code>{{ s.page_ref }}</code></p>
            <p class="kv"><span>核对签字：</span>{{ s.verifier }}；{{ s.signature }}</p>
            <p class="kv"><span>原核对口径时点：</span><time :data-testid="`signoff-original-time-${s.signoff_id}`">{{ s.caliber_time }}</time></p>
            <div class="case-actions">
              <label class="inline-field">
                转移到设备轮次
                <select :data-testid="`transfer-round-select-${s.signoff_id}`" v-model="transferRoundChoice[s.signoff_id]">
                  <option v-for="r in (bundle.rounds ?? [])" :key="r.round_id" :value="r.round_id">{{ r.round_id }} · {{ r.kind_label || r.kind }}</option>
                </select>
              </label>
              <button class="btn primary" type="button" :data-testid="`transfer-${s.signoff_id}`"
                      :disabled="busy !== ''" @click="onTransfer(s)">转移已复核凭据并出具补审</button>
            </div>
            <div v-if="s.transfer" class="transfer-box" :data-testid="`signoff-transfer-${s.signoff_id}`">
              已转移：新凭据 <code>{{ s.transfer.credential_id }}</code> → 轮次 {{ s.transfer.target_round_id }}；
              补审 <code>{{ s.transfer.supplementary_review_id }}</code>；补审口径时点 {{ s.transfer.caliber_time }}
            </div>
          </article>
        </div>

        <div v-if="(bundle.supplementary_reviews ?? []).length" class="review-list">
          <h4>补审结果（不同口径时点）</h4>
          <article v-for="rv in (bundle.supplementary_reviews ?? [])" :key="rv.review_id"
                   class="review-card" :data-testid="`review-${rv.review_id}`">
            <div class="round-head">
              <strong>{{ rv.review_id }}</strong>
              <span class="review-result" :data-testid="`review-result-${rv.review_id}`">{{ rv.result }}（{{ rv.status }}）</span>
            </div>
            <p class="kv"><span>类型：</span>{{ rv.type }}　<span>复核人：</span>{{ rv.reviewer }}</p>
            <p class="kv"><span>原口径时点：</span>{{ rv.source_caliber_time }}　<span>补审口径时点：</span>
              <time :data-testid="`review-caliber-${rv.review_id}`">{{ rv.caliber_time }}</time></p>
            <p class="kv"><span>目标轮次：</span>{{ rv.target_round_id }}（引用 {{ rv.target_ref_id }}）　<span>新凭据：</span>{{ rv.credential_id }}</p>
            <p class="review-conclusion">{{ rv.conclusion }}</p>
          </article>
        </div>
      </section>

      <!-- 年报发布查看与复算 -->
      <section class="console-section">
        <h3>年报发布查看：哪一轮设备实际入报，用已发布报告复算</h3>
        <div class="report-grid">
          <article v-for="rpt in (bundle.reports ?? [])" :key="rpt.id"
                   class="report-card" :data-testid="`publish-report-${rpt.id}`">
            <div class="round-head">
              <strong>{{ rpt.报告年份 }} · {{ rpt.保护项目 }}</strong>
              <span :class="['status-badge', rpt.status === '已发布' ? 'badge-frozen' : 'badge-draft']"
                    :data-testid="`report-status-${rpt.id}`">{{ rpt.status }}</span>
            </div>
            <p class="kv"><span>编制人：</span>{{ rpt.编制人 }}　<span>编制日期：</span>{{ rpt.编制日期 }}</p>
            <p class="kv"><span>当前选用引用：</span>
              <code :data-testid="`report-selected-ref-${rpt.id}`">{{ rpt.selected_ref_id || '—' }}</code></p>
            <p class="kv"><span>实际入报轮次：</span>
              <strong :data-testid="`report-entered-round-${rpt.id}`">{{ rpt.adopted_round_id || rpt.published_stats_ref?.round_id || '尚未发布采用' }}</strong>
            </p>
            <div v-if="rpt.stats_citation" class="group-chips">
              <span class="group-chip chip-qualified">入报合格 {{ rpt.stats_citation.values?.qualified }}</span>
              <span class="group-chip chip-unqualified">入报不合格 {{ rpt.stats_citation.values?.unqualified }}</span>
              <span class="group-chip chip-decommissioned">入报已停用 {{ rpt.stats_citation.values?.decommissioned }}</span>
              <span class="group-chip chip-abnormal">入报异常 {{ rpt.stats_citation.values?.abnormal }}</span>
            </div>
            <div v-if="rpt.published_at" class="kv"><span>冻结发布时间：</span>{{ rpt.published_at }}</div>

            <div class="card-actions">
              <button class="btn" type="button" :data-testid="`recompute-report-${rpt.id}`"
                      :disabled="busy === `rep-${rpt.id}`" @click="recomputeReportView(rpt.id)">
                {{ busy === `rep-${rpt.id}` ? '复算中…' : '用已发布报告复算' }}
              </button>
              <template v-if="refsForReport(rpt.id).length">
                <select class="ref-select" :data-testid="`publish-ref-select-${rpt.id}`" v-model="publishRefChoice[rpt.id]">
                  <option v-for="ref in refsForReport(rpt.id)" :key="ref.ref_id" :value="ref.ref_id">
                    {{ ref.ref_id }}（{{ ref.round_id }}）
                  </option>
                </select>
                <button class="btn primary" type="button" :data-testid="`publish-action-${rpt.id}`"
                        :disabled="busy !== ''" @click="onPublish(rpt.id)">审核发布并冻结引用</button>
              </template>
            </div>
            <div v-if="reportRecompute[rpt.id]" :data-testid="`report-recompute-box-${rpt.id}`"
                 :class="['recompute-box', reportRecompute[rpt.id].matches ? 'match' : 'mismatch']">
              <strong>{{ reportRecompute[rpt.id].matches ? '已发布报告复算一致 ✓' : '复算不一致 ✗' }}</strong>
              <span>入报轮次：{{ reportRecompute[rpt.id].entered_round_id }}；引用：{{ reportRecompute[rpt.id].ref_id }}</span>
              <span v-if="reportRecompute[rpt.id].recompute">
                冻结 合格{{ reportRecompute[rpt.id].recompute.frozen?.qualified }}/不合格{{ reportRecompute[rpt.id].recompute.frozen?.unqualified }}/停用{{ reportRecompute[rpt.id].recompute.frozen?.decommissioned }}/异常{{ reportRecompute[rpt.id].recompute.frozen?.abnormal }}
                ｜复算 合格{{ reportRecompute[rpt.id].recompute.recomputed?.qualified }}/不合格{{ reportRecompute[rpt.id].recompute.recomputed?.unqualified }}/停用{{ reportRecompute[rpt.id].recompute.recomputed?.decommissioned }}/异常{{ reportRecompute[rpt.id].recompute.recomputed?.abnormal }}
              </span>
              <span v-else-if="reportRecompute[rpt.id].error" class="error-text">{{ reportRecompute[rpt.id].error }}</span>
            </div>
          </article>
        </div>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  adoptReference,
  jointSubmit,
  publishReport,
  recomputeReference,
  recomputeReport,
  signatureReturn,
  transferSignoff,
  calibrationUpdate,
  fetchWorkflowState,
  type JsonDict,
} from '@/api/annual-review'

const bundle = ref<JsonDict | null>(null)
const state = ref<'loading' | 'ready' | 'error'>('loading')
const feedback = ref<{ kind: 'ok' | 'err'; text: string } | null>(null)
const busy = ref('')
const recomputeResults = ref<Record<string, JsonDict>>({})
const reportRecompute = ref<Record<number, JsonDict>>({})
const roundChoice = ref<Record<string, string>>({})
const caseSignoffChoice = ref<Record<string, string>>({})
const transferRoundChoice = ref<Record<string, string>>({})
const publishRefChoice = ref<Record<number, string>>({})

function sourceLabel(source: string): string {
  const map: Record<string, string> = {
    equipment_calib: '设备校准台账',
    equipment_round_package: '登记轮次包',
    frozen_reference_snapshot: '冻结引用快照',
    missing: '无记录',
  }
  return map[source] ?? source
}

function refsForReport(reportId: number): JsonDict[] {
  return ((bundle.value?.references ?? []) as JsonDict[]).filter((r) => Number(r.report_id) === Number(reportId))
}

function errText(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败'
}

async function load() {
  state.value = 'loading'
  try {
    const data = await fetchWorkflowState()
    bundle.value = data
    state.value = 'ready'
    // 为选择控件补默认值（保留用户已选）。
    for (const c of (data.cases ?? []) as JsonDict[]) {
      if (!roundChoice.value[c.case_id]) roundChoice.value[c.case_id] = String(c.round_id || 'EQ-2026-R2')
      if (!caseSignoffChoice.value[c.case_id] && (c.signoff_ids ?? []).length) {
        caseSignoffChoice.value[c.case_id] = String(c.signoff_ids[0])
      }
    }
    for (const s of (data.signoffs ?? []) as JsonDict[]) {
      if (!transferRoundChoice.value[s.signoff_id]) transferRoundChoice.value[s.signoff_id] = 'EQ-2026-R2'
    }
    for (const rpt of (data.reports ?? []) as JsonDict[]) {
      const refs = refsForReport(Number(rpt.id))
      if (!publishRefChoice.value[Number(rpt.id)]) {
        publishRefChoice.value[Number(rpt.id)] = String(rpt.selected_ref_id || refs[refs.length - 1]?.ref_id || '')
      }
    }
  } catch (error) {
    state.value = 'error'
    feedback.value = { kind: 'err', text: errText(error) }
  }
}

async function runAction(key: string, fn: () => Promise<JsonDict>, okText?: string) {
  if (busy.value) return
  busy.value = key
  feedback.value = null
  try {
    const res = await fn()
    feedback.value = { kind: 'ok', text: String(res.message || okText || '操作完成') }
    await load()
  } catch (error) {
    feedback.value = { kind: 'err', text: errText(error) }
  } finally {
    busy.value = ''
  }
}

async function recomputeRef(ref: JsonDict) {
  busy.value = `rec-${ref.ref_id}`
  feedback.value = null
  try {
    recomputeResults.value[String(ref.ref_id)] = await recomputeReference(String(ref.ref_id))
  } catch (error) {
    feedback.value = { kind: 'err', text: errText(error) }
  } finally {
    busy.value = ''
  }
}

async function recomputeReportView(reportId: number) {
  busy.value = `rep-${reportId}`
  feedback.value = null
  try {
    reportRecompute.value[reportId] = await recomputeReport(reportId)
  } catch (error) {
    feedback.value = { kind: 'err', text: errText(error) }
  } finally {
    busy.value = ''
  }
}

function adoptRef(ref: JsonDict) {
  const reportId = Number(ref.report_id)
  void runAction(`adopt-${ref.ref_id}`, () => adoptReference(reportId, String(ref.ref_id)),
    `已采用引用 ${ref.ref_id}`).then(() => {
    // 采用后把发布面板的引用选择同步到刚采用的轮次引用。
    publishRefChoice.value[reportId] = String(ref.ref_id)
  })
}

function onSignatureReturn(c: JsonDict) {
  const signoffId = caseSignoffChoice.value[c.case_id] || (c.signoff_ids ?? [])[0]
  void runAction(`return-${c.case_id}`, () => signatureReturn(String(c.case_id), signoffId ? String(signoffId) : undefined))
}

function onCalibrationUpdate(c: JsonDict) {
  const roundId = roundChoice.value[c.case_id]
  void runAction(`calib-${c.case_id}`, () => calibrationUpdate(String(c.case_id), roundId))
}

function onJointSubmit(c: JsonDict) {
  const roundId = roundChoice.value[c.case_id]
  const signoffId = caseSignoffChoice.value[c.case_id] || (c.signoff_ids ?? [])[0]
  void runAction(`joint-${c.case_id}`, () => jointSubmit(String(c.case_id), roundId, signoffId ? String(signoffId) : undefined))
}

function onTransfer(s: JsonDict) {
  const roundId = transferRoundChoice.value[s.signoff_id]
  void runAction(`transfer-${s.signoff_id}`, () => transferSignoff(String(s.signoff_id), roundId))
}

function onPublish(reportId: number) {
  const refId = publishRefChoice.value[reportId] || undefined
  void runAction(`publish-${reportId}`, () => publishReport(reportId, refId), `年报 ${reportId} 已审核发布并冻结引用`)
    .then(() => recomputeReportView(reportId))
}

async function runGuidedScenario() {
  if (busy.value) return
  busy.value = 'scenario'
  feedback.value = null
  try {
    // 与题述顺序一致：培训页回签 → 同稿联合提交（R2 校准更新+回签）→ 凭据转移补审
    // → 编制人采用 R2 引用 → 审核发布真实采用并冻结。各步均幂等，可重复推进。
    await signatureReturn('EXT-2026-AR02', 'TS-2026-TR01-P1')
    await jointSubmit('EXT-2026-AR02', 'EQ-2026-R2', 'TS-2026-TR01-P1')
    await transferSignoff('TS-2026-TR01-P1', 'EQ-2026-R2')
    await adoptReference(2, 'STAT-2026-AR02-R2')
    const published = await publishReport(2, 'STAT-2026-AR02-R2')
    feedback.value = { kind: 'ok', text: String(published.message || '完整场景推进完成：2026 年报已按 R2 轮发布并冻结') }
    await load()
    reportRecompute.value[2] = await recomputeReport(2)
    recomputeResults.value['STAT-2026-AR02-R2'] = await recomputeReference('STAT-2026-AR02-R2')
  } catch (error) {
    feedback.value = { kind: 'err', text: errText(error) }
  } finally {
    busy.value = ''
  }
}

onMounted(load)
</script>

<style scoped>
.console-section { background: #fff; border: 1px solid var(--border); border-radius: 12px; padding: 18px; margin-bottom: 22px; }
.console-section h3 { margin: 0 0 6px; font-size: 17px; color: #163e32; }
.section-hint { margin: 0 0 14px; font-size: 12.5px; color: var(--muted); line-height: 1.7; }
.feedback { border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; font-size: 13.5px; line-height: 1.6; }
.feedback-ok { background: #e7f4e4; border: 1px solid #b7dcb0; color: #1d5c33; }
.feedback-err { background: #fdecea; border: 1px solid #f5c2c0; color: #b42318; }
.round-grid, .ref-grid, .signoff-grid, .report-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
.round-card, .ref-card, .signoff-card, .report-card, .case-card, .review-card {
  border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; background: #fcfdfb;
}
.case-card, .review-card { background: #fff; margin-bottom: 14px; }
.round-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
.round-head strong, .case-id, .ref-id { font-size: 14.5px; color: #173c32; }
.round-card h4 { margin: 0 0 8px; font-size: 14px; line-height: 1.5; color: #234; }
.round-meta { display: grid; grid-template-columns: auto 1fr; gap: 3px 10px; margin: 0 0 10px; font-size: 12.5px; }
.round-meta dt { color: var(--muted); }
.round-meta dd { margin: 0; }
.kind-badge, .status-badge, .review-result {
  font-size: 11.5px; padding: 2px 9px; border-radius: 999px; white-space: nowrap;
  background: #e6ede7; color: #344e40; border: 1px solid var(--border);
}
.kind-draft { background: #fef3c7; color: #92600a; border-color: #f3dfa0; }
.kind-supplemented { background: #dbeafe; color: #1d4ed8; border-color: #bfd6f7; }
.kind-published_frozen { background: #dcfce7; color: #166534; border-color: #b6e7c4; }
.badge-frozen { background: #dcfce7; color: #166534; border-color: #b6e7c4; }
.badge-draft { background: #fef3c7; color: #92600a; border-color: #f3dfa0; }
.badge-case { background: #e0e7ff; color: #3730a3; border-color: #c7d2fe; }
.group-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; }
.group-chip { font-size: 12px; padding: 3px 10px; border-radius: 999px; border: 1px solid var(--border); background: #f1f5f9; color: #334155; }
.chip-qualified { background: #dcfce7; border-color: #b6e7c4; color: #166534; font-weight: 600; }
.chip-unqualified { background: #fee2e2; border-color: #fecaca; color: #991b1b; font-weight: 600; }
.chip-pending { background: #fef3c7; border-color: #fde68a; color: #92400e; }
.chip-calibrated { background: #e0f2fe; border-color: #bae6fd; color: #075985; }
.chip-decommissioned { background: #e5e7eb; border-color: #cbd5e1; color: #374151; font-weight: 600; }
.chip-abnormal { background: #ffedd5; border-color: #fed7aa; color: #9a3412; font-weight: 600; }
.round-note { font-size: 12px; color: var(--muted); line-height: 1.65; margin: 6px 0 0; }
.kv { font-size: 12.5px; line-height: 1.7; margin: 4px 0; color: #334155; }
.kv span { color: var(--muted); }
.kv code, .transfer-box code, .joint-row code { font-family: 'IBM Plex Mono', monospace; font-size: 11.5px; background: #eef3ee; padding: 1px 5px; border-radius: 4px; color: #173c32; }
.fingerprint { font-size: 11px; color: #94a3b8; margin: 6px 0; word-break: break-all; }
.card-actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 10px; }
.card-actions .btn { min-height: 34px; padding: 5px 12px; font-size: 12.5px; }
.ref-select, .inline-field select { font: inherit; font-size: 12.5px; padding: 6px 8px; border: 1px solid #9eafa4; border-radius: 6px; background: #fff; max-width: 100%; }
.recompute-box { margin-top: 10px; border-radius: 8px; padding: 8px 12px; font-size: 12px; display: flex; flex-direction: column; gap: 3px; }
.recompute-box.match { background: #ecfdf3; border: 1px solid #abefc6; color: #067647; }
.recompute-box.mismatch { background: #fef3f2; border: 1px solid #fecdca; color: #b42318; }
.case-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.case-title { font-size: 13px; color: #334155; }
.case-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 12px 0; padding: 10px; background: #f6f9f5; border-radius: 8px; }
.inline-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.case-actions .btn { min-height: 36px; padding: 6px 12px; font-size: 12.5px; }
.timeline { margin-top: 8px; }
.timeline h5, .joint-list h5, .review-list h4 { margin: 10px 0 6px; font-size: 13px; color: #344e40; }
.timeline ol { margin: 0; padding: 0; list-style: none; max-height: 260px; overflow-y: auto; }
.timeline-event { display: grid; grid-template-columns: 150px 130px 1fr; gap: 8px; padding: 7px 4px; border-bottom: 1px dashed #e2e8f0; font-size: 12.5px; line-height: 1.6; }
.timeline-event time { color: var(--muted); font-family: 'IBM Plex Mono', monospace; font-size: 11.5px; }
.event-actor { color: #175849; font-weight: 600; }
.event-text { color: #334155; }
.joint-row { font-size: 12.5px; line-height: 1.7; margin: 4px 0; }
.transfer-box { margin-top: 10px; padding: 8px 12px; background: #eef6ff; border: 1px solid #bfd6f7; border-radius: 8px; font-size: 12.5px; line-height: 1.7; color: #1e40af; }
.review-list { margin-top: 16px; }
.review-card { margin-bottom: 12px; }
.review-result { background: #dcfce7; color: #166534; border-color: #b6e7c4; font-weight: 700; }
.review-conclusion { font-size: 13px; line-height: 1.8; color: #334155; background: #f8fafc; border-radius: 8px; padding: 10px 12px; margin: 8px 0 0; }
@media (max-width: 720px) {
  .timeline-event { grid-template-columns: 1fr; gap: 2px; }
  .round-grid, .ref-grid, .signoff-grid, .report-grid { grid-template-columns: 1fr; }
}
</style>
