<template>
  <div class="page-root wb-stack">
    <template v-if="lab">
      <!-- 顶部操作栏（同「新增测试题」页）：返回实验列表；版本 / 自检 / 流程操作 / 今日额度靠右 -->
      <div class="lab-topbar">
        <el-button @click="router.push('/labs/manage')">← 返回</el-button>
        <div style="flex: 1" />
        <el-select v-if="lab.versions.length" :model-value="selId" size="default" style="width: 120px" @update:model-value="select">
          <el-option v-for="v in lab.versions" :key="v.id" :label="`v${v.version_no}${v.id === lab.current_version_id ? ' · 最新' : ''}`" :value="v.id" />
        </el-select>
        <WbTag v-if="selRow" :color="CHECK_COLOR[selRow.check_status]">{{ checking ? '自检中…' : CHECK_TEXT[selRow.check_status] }}</WbTag>
        <!-- 状态感知：自检通过后这里变成「提交审核」，提交后变成「审核」「启用」「停用」，全部就地完成 -->
        <LabFlowBar :lab="lab" :pending="checking || sending" @changed="reloadLab" @ai="onFlowAi" />
        <span class="hd__quota" :class="{ 'is-low': quota && quota.left <= 3 }" :title="`每位管理员每天最多用 AI 修改 ${quota?.limit ?? 30} 个实验；同一个实验当天内改多少次都只算一次，自动修复不计`">今日已用 <b class="wb-mono">{{ quota?.used ?? 0 }} / {{ quota?.limit ?? 30 }}</b> 个实验</span>
      </div>

      <!-- 实验信息 -->
      <div class="surface wb-pad hd" :style="{ '--c': SUBJECT_META[lab.subject].color }">
        <span class="wb-stripe" />
        <div class="hd__main">
          <h1 class="hd__h1"><SvgIcon name="sparkle" :size="16" />{{ lab.name }} · AI 创建<small class="wb-mono">{{ lab.code }}</small></h1>
          <div class="hd__tags">
            <WbTag :color="LAB_STATUS[lab.status].color" dot>{{ LAB_STATUS[lab.status].text }}</WbTag>
            <WbTag :color="SUBJECT_META[lab.subject].color">{{ SUBJECT_LABEL[lab.subject] }}</WbTag>
            <WbTag v-if="lab.grade">{{ lab.grade }}</WbTag>
          </div>
        </div>
      </div>

      <div class="ai">
        <!-- 左：对话 -->
        <section class="surface ai__chat">
          <div ref="listEl" class="ai__list">
            <div v-if="!messages.length && !sending" class="ai__empty">
              <SvgIcon name="sparkle" :size="26" />
              <h3>描述你想要的实验</h3>
              <p>说清楚想让学生看明白哪个概念、能调哪些参数、想看什么曲线。AI 会生成实验，右边立即预览，不满意可以继续说，它只改你提到的地方。</p>
              <div class="ai__eg">
                <button v-for="e in examples" :key="e" type="button" @click="draft = e">{{ e }}</button>
              </div>
            </div>
            <template v-for="m in messages" :key="m.id">
              <div v-if="m.role === 'user'" class="msg msg--user"><div class="msg__b" :class="{ 'is-fix': m.is_fix }">{{ m.is_fix ? '自检发现问题，自动让 AI 修复' : m.content }}</div></div>
              <div v-else class="msg msg--ai" :class="{ 'is-fail': m.failed }">
                <div class="msg__av"><SvgIcon name="sparkle" :size="14" /></div>
                <div class="msg__body">
                  <div class="msg__b">{{ m.content }}</div>
                  <button v-if="m.version_id" type="button" class="msg__ver" :class="{ on: m.version_id === selId }" @click="select(m.version_id)">生成了 v{{ m.version_no }} · 点击预览</button>
                  <details v-if="m.assumptions" class="msg__as"><summary>公式与假设（审核对照用）</summary>{{ m.assumptions }}</details>
                </div>
              </div>
            </template>
            <div v-if="sending" class="msg msg--ai">
              <div class="msg__av is-spin"><SvgIcon name="sparkle" :size="14" /></div>
              <div class="msg__body"><div class="msg__b">{{ autoFixing ? '自检发现问题，AI 正在自动修复（不占用次数）…' : 'AI 正在设计实验…' }}已用 {{ elapsed }} 秒。{{ deep ? '深度思考通常需要 1～3 分钟' : '通常几秒到半分钟' }}，请不要关闭页面。</div></div>
            </div>
          </div>
          <div class="ai__input">
            <el-input v-model="draft" type="textarea" :rows="3" resize="none" maxlength="1000" show-word-limit :disabled="sending || (quota?.left ?? 1) <= 0"
              :placeholder="messages.length ? '继续说想改什么，例如：把弹簧画粗一点，再加一个速度箭头' : '例如：做一个水平弹簧振子，能调质量和弹簧系数，看 x-t 图'" @keydown.enter.exact.prevent="send()" />
            <div class="ai__send">
              <el-checkbox v-model="deep" :disabled="sending" size="small" title="开启后 AI 会先长时间推理再作答：更慢、更耗额度，适合很复杂或默认模式生成不好的实验">深度思考</el-checkbox>
              <span class="wb-muted ai__hint">Enter 发送</span>
              <el-button type="primary" :loading="sending" :disabled="!draft.trim() || (quota?.left ?? 1) <= 0" @click="send()"><template #icon><SvgIcon name="wb_send" :size="14" /></template>发送</el-button>
            </div>
          </div>
        </section>

        <!-- 右：预览 + 自检 + 公式与假设 -->
        <div class="ai__side">
          <div v-if="selVersion" class="ai__chk">
            <div v-if="selRow?.check_status === 'fail'" class="ai__fail">
              <b>自检未通过：</b>
              <span v-for="(i, k) in (selVersion.check_report?.issues ?? []).slice(0, 4)" :key="k"><code>{{ i.path || '整体' }}</code>{{ i.message }}</span>
              <el-button size="small" type="primary" plain :disabled="sending" @click="fixByAi()">让 AI 修复</el-button>
            </div>
            <div v-else-if="selRow?.check_status === 'pass'" class="ai__ok">自检通过：结构、表达式、数值稳定性都没问题。提交审核前，请先自己在下面的预览里调一调参数。</div>
          </div>
          <div v-loading="loadingSpec" class="ai__prev">
            <LabPlayer v-if="selVersion" :key="selVersion.id" :spec="selVersion.spec" />
            <div v-else-if="!loadingSpec" class="surface ai__noprev">还没有生成内容。在左边描述你想要的实验，AI 生成后这里会出现预览。</div>
          </div>
          <details v-if="selVersion" class="surface wb-pad ai__json"><summary>查看规格 JSON（只读）</summary><pre>{{ JSON.stringify(selVersion.spec, null, 2) }}</pre></details>
        </div>
      </div>
    </template>
    <el-empty v-else-if="!loading" description="实验不存在或已删除" class="surface" />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import LabPlayer from '@/components/labs/LabPlayer.vue'
import LabFlowBar from '@/components/labs/LabFlowBar.vue'
import WbTag from '@/components/wrong-book/WbTag.vue'
import { selfCheck } from '@/components/labs/engine/selfcheck'
import { labManageApi, type AiMessage, type AiQuota, type CheckReport, type LabDetail, type LabVersionFull } from '@/api/labManage'
import { SUBJECT_LABEL, SUBJECT_META } from '@/components/labs/registry'
import { CHECK_COLOR, CHECK_TEXT, LAB_STATUS } from '@/components/labs/labStatus'
import '@/views/wrong-book/wrongBook.css'

/** AI 创建页（12 §15.3）：对话生成 / 改稿，右侧用学生端同一个播放器预览；每个新版本自动跑框架自检并存档，自检通过后才能提交审核 */
const route = useRoute()
const router = useRouter()
const id = Number(route.params.id)
const lab = ref<LabDetail | null>(null)
const loading = ref(true)
const messages = ref<AiMessage[]>([])
const quota = ref<AiQuota>()
const draft = ref('')
const deep = ref(false)
const sending = ref(false)
const autoFixing = ref(false)       // 自检没通过时自动让 AI 修复（不计额度，最多 3 轮）
let autoFixRound = 0
const elapsed = ref(0)
const selId = ref<number | null>(null)
const selVersion = ref<LabVersionFull | null>(null)
const loadingSpec = ref(false)
const checking = ref(false)
const listEl = ref<HTMLElement>()
let timer = 0

const examples = [
  '做一个水平弹簧振子：能调质量和弹簧系数，看位移—时间图，探究周期和质量的关系',
  '做一个函数图像实验：y = a·sin(bx + c)，能调振幅、频率和相位，对比 y = sin x',
  '做一个自由落体实验：能调初始高度和重力加速度，看位置、速度随时间的变化',
]

const selRow = computed(() => lab.value?.versions.find((v) => v.id === selId.value) ?? null)

const scrollDown = () => nextTick(() => { if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight })

async function loadSession() {
  const s = await labManageApi.aiSession(id)
  messages.value = s.messages; quota.value = s.quota
  scrollDown()
}
async function reloadLab() { lab.value = await labManageApi.detail(id) }

async function select(vid: number) {
  selId.value = vid; loadingSpec.value = true
  try {
    selVersion.value = await labManageApi.version(id, vid)
    // 还没自检过的版本（刚生成的）：在前端框架里自检，结果存档
    if (selVersion.value.check_status === 'none') await runCheck(selVersion.value)
  } catch { /* 请求拦截器已提示 */ } finally { loadingSpec.value = false }
}
async function runCheck(v: LabVersionFull) {
  checking.value = true
  try {
    const r = selfCheck(v.spec)
    const report: CheckReport = { ok: r.ok, issues: r.issues }
    const { check_status } = await labManageApi.saveCheck(id, v.id, report)
    v.check_status = check_status; v.check_report = report
    await reloadLab()
  } catch { /* 已提示 */ } finally { checking.value = false }
}

async function send(text?: string, fix = false) {
  const msg = (text ?? draft.value).trim()
  if (!msg || sending.value) return
  sending.value = true; elapsed.value = 0; autoFixing.value = fix
  if (!fix) autoFixRound = 0          // 人发起的新一轮：自动修复次数重新计
  timer = window.setInterval(() => (elapsed.value += 1), 1000)
  messages.value = [...messages.value, { id: -1, role: 'user', content: msg, assumptions: null, version_id: null, version_no: null, failed: false, created_at: new Date().toISOString() }]
  if (text === undefined) draft.value = ''
  scrollDown()
  let generated = false
  try {
    const r = await labManageApi.aiChat(id, msg, deep.value, fix)
    await Promise.all([loadSession(), reloadLab()])
    await select(r.version_id)
    generated = true
    ElMessage.success(fix ? `已自动修复，生成 v${r.version_no}` : `已生成 v${r.version_no}（${r.mode === 'patch' ? '局部修改' : '完整规格'}）`)
  } catch {
    await Promise.all([loadSession().catch(() => {}), reloadLab().catch(() => {})])      // 失败也记了一条消息、占用了额度
  } finally { sending.value = false; autoFixing.value = false; clearInterval(timer) }
  // 生成后自检没通过：自动让 AI 修复，最多 3 轮，不计入额度；还不行就停下，由人决定
  if (generated && selVersion.value?.check_status === 'fail' && autoFixRound < 3) { autoFixRound += 1; await fixByAi(true) }
}

/** 流程条上的「AI 修复 / 去自检」：已经在这个页面里了——有问题就直接让 AI 修，没自检过就立刻自检 */
function onFlowAi() {
  const v = selVersion.value
  if (!v) { document.querySelector<HTMLTextAreaElement>('.ai__input textarea, textarea')?.focus(); return }
  if (v.check_status === 'fail') fixByAi()
  else if (v.check_status === 'none') runCheck(v)
}
function fixByAi(auto = false) {
  const issues = selVersion.value?.check_report?.issues ?? []
  if (!auto) autoFixRound = 0
  return send(`框架自检发现下面这些问题，请修复（只改有问题的地方，优先用 patch）：\n${issues.slice(0, 10).map((i) => `- ${i.path || '整体'}：${i.message}`).join('\n')}`, true)
}

onMounted(async () => {
  try {
    await Promise.all([reloadLab(), loadSession()])
    if (lab.value?.current_version_id) await select(lab.value.current_version_id)
  } catch { lab.value = null } finally { loading.value = false }
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.hd { position: relative; display: flex; align-items: center; gap: 16px; flex-wrap: wrap; padding-left: 18px; overflow: hidden; }
.hd__main { flex: 1 1 300px; min-width: 0; }
.hd__h1 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-1); }
.hd__h1 :deep(.svg-icon) { color: var(--indigo); }
.hd__h1 small { font-size: 11.5px; font-weight: 400; color: var(--text-3); }
.hd__tags { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.hd__quota { font-size: 12.5px; color: var(--text-3); }
.hd__quota b { color: var(--text-1); }
.hd__quota.is-low b { color: var(--red); }

.ai { display: grid; grid-template-columns: 380px minmax(0, 1fr); gap: 10px; align-items: start; }
.ai__chat { display: flex; flex-direction: column; height: calc(100vh - 230px); min-height: 520px; position: sticky; top: 0; padding: 0; }
.ai__list { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 12px; }
.ai__empty { margin: auto 0; text-align: center; color: var(--text-2); }
.ai__empty > :deep(.svg-icon) { color: var(--indigo); }
.ai__empty h3 { margin: 8px 0 6px; font-size: 15px; color: var(--text-1); }
.ai__empty p { margin: 0 0 14px; font-size: 12.5px; line-height: 1.7; }
.ai__eg { display: flex; flex-direction: column; gap: 8px; }
.ai__eg button { padding: 8px 12px; border: 1px dashed var(--border-strong, var(--border)); border-radius: 6px; background: transparent; font: inherit; font-size: 12.5px; line-height: 1.6; text-align: left; color: var(--text-2); cursor: pointer; }
.ai__eg button:hover { color: var(--indigo); border-color: var(--indigo); background: color-mix(in srgb, var(--indigo) 5%, transparent); }
.msg { display: flex; gap: 8px; }
.msg--user { justify-content: flex-end; }
.msg--user .msg__b { max-width: 88%; padding: 8px 12px; border-radius: 8px 8px 2px 8px; font-size: 13.5px; line-height: 1.65; white-space: pre-wrap; word-break: break-word; color: #fff; background: linear-gradient(135deg, #7aa2ff, #5e8df9); }
.msg--user .msg__b.is-fix { font-size: 12.5px; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.msg__av { flex-shrink: 0; display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; color: #fff; background: linear-gradient(135deg, var(--indigo), #8b5cf6); }
.msg__av.is-spin { animation: ai-pulse 1.2s ease-in-out infinite; }
@keyframes ai-pulse { 50% { opacity: 0.45; transform: scale(0.92); } }
.msg__body { min-width: 0; flex: 1; }
.msg--ai .msg__b { padding: 8px 12px; border-radius: 2px 8px 8px 8px; font-size: 13.5px; line-height: 1.65; white-space: pre-wrap; word-break: break-word; color: var(--text-1); background: color-mix(in srgb, var(--text-3) 10%, transparent); }
.msg--ai.is-fail .msg__b { color: var(--red); background: color-mix(in srgb, var(--red) 8%, transparent); }
.msg__ver { margin-top: 6px; padding: 2px 10px; border: 1px solid color-mix(in srgb, var(--indigo) 35%, transparent); border-radius: 9999px; background: transparent; font: inherit; font-size: 12px; color: var(--indigo); cursor: pointer; }
.msg__ver.on { color: #fff; border-color: transparent; background: var(--indigo); }
.msg__as { margin-top: 6px; font-size: 12px; line-height: 1.7; color: var(--text-2); }
.msg__as summary { cursor: pointer; color: var(--text-3); }
.ai__input { padding: 10px 12px 12px; border-top: 1px solid var(--border); }
.ai__send { display: flex; align-items: center; gap: 10px; margin-top: 8px; font-size: 12px; }
.ai__hint { margin-left: auto; }

.ai__side { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.ai__fail { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 14px; padding: 8px 12px; border-left: 3px solid var(--red); border-radius: 4px; font-size: 12.5px; line-height: 1.6; color: var(--text-1); background: color-mix(in srgb, var(--red) 8%, transparent); }
.ai__fail code { margin-right: 6px; padding: 1px 6px; border-radius: 4px; font-size: 11.5px; color: var(--red); background: color-mix(in srgb, var(--red) 10%, transparent); }
.ai__ok { padding: 8px 12px; border-left: 3px solid var(--green); border-radius: 4px; font-size: 12.5px; color: var(--text-1); background: color-mix(in srgb, var(--green) 8%, transparent); }
.ai__prev { min-height: 120px; }
.ai__noprev { padding: 60px 20px; text-align: center; font-size: 13px; color: var(--text-3); }
.ai__json summary { cursor: pointer; font-size: 13px; font-weight: 600; color: var(--text-1); }
.ai__json pre { max-height: 360px; overflow: auto; margin: 10px 0 0; padding: 10px; border-radius: 4px; font-size: 12px; line-height: 1.6; color: var(--text-1); background: color-mix(in srgb, var(--text-3) 9%, transparent); }
@media (max-width: 1000px) { .ai { grid-template-columns: 1fr; } .ai__chat { position: static; height: 560px; } }
</style>
