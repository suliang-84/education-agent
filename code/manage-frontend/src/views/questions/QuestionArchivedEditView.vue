<template>
  <div class="page-root archived-edit" v-loading="loading">

    <!-- ── 顶部操作栏 ── -->
    <div class="form-topbar">
      <el-button @click="$router.push('/questions')">← 返回</el-button>
      <div style="flex:1" />
      <el-button @click="handleSave" :loading="saving">
        <SvgIcon v-if="!saving" name="save" :size="14" style="margin-right:4px" />
        保存题目
      </el-button>
      <button class="btn-pink" type="button" @click="handleSaveAndActivate" :disabled="saving">
        <SvgIcon name="play" :size="13" style="margin-right:4px" />
        保存并启用
      </button>
    </div>

    <div v-if="question" class="qpage surface">

      <!-- ══ 题目档案头：这道题是什么、属于哪里、难不难——一眼看全，编辑时随下面的修改实时更新 ══ -->
      <header class="qh">
        <div class="qh__top">
          <svg class="qh__ic" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9z"/><path d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9zM18 3.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7zM18.5 15.5l.6 1.5 1.5.6-1.5.6-.6 1.5-.6-1.5-1.5-.6 1.5-.6z"/></svg>
          
          <h3 class="qh__title">编辑已归档题目</h3>
          <div class="qh__right">
            <span class="qh__hint"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8zM18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/></svg>修改后可直接保存，或「保存并启用」重新上线</span>
            <!-- 状态：右上角的实心胶囊，带状态图标 -->
            <span class="qstatus" :class="`is-${question.status}`">
              <svg v-if="question.status === 'published'" width="16" height="16" viewBox="0 0 24 24"><path fill="currentColor" d="M12 2.2l2.5 1.8 3.1-.3 1.3 2.8 2.8 1.4-.3 3.1L23 12l-1.8 2.5.3 3.1-2.8 1.4-1.3 2.8-3.1-.3L12 21.8 9.5 20l-3.1.3-1.3-2.8-2.8-1.4.3-3.1L1 12l1.8-2.5-.3-3.1 2.8-1.4 1.3-2.8 3.1.3z"/><path fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M7.8 12.3l2.9 2.9 5.5-5.9"/></svg>
              <svg v-else-if="question.status === 'pending_review'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" fill="currentColor" fill-opacity="0.2"/><path d="M12 7v5.2l3.2 2"/></svg>
              <svg v-else-if="question.status === 'analyzing'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="12" cy="12" r="9" stroke-opacity="0.25"/><path d="M12 3a9 9 0 019 9"/></svg>
              <svg v-else-if="question.status === 'archived'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h16v11H4zM3 4.5h18V8H3zM10 12.5h4"/></svg>
              <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M15 4l5 5L9.5 19.5 4 20l.5-5.5z"/></svg>
              {{ QuestionStatusLabels[question.status as QuestionStatus] ?? question.status }}
            </span>
          </div>
        </div>
        <div class="qh__meta">
          <span class="qm qm--type"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M5 3.5h9.5L19 8v12.5H5zM8.5 12h7M8.5 15.5h4.5"/></svg>{{ questionTypeLabel }}</span>
          <i class="qm__dot" />
          <span class="qm qm--diff" :class="`is-${form.difficulty}`"><b class="qmeter"><i /><i /><i /></b>{{ difficultyLabel }}</span>
          <i class="qm__dot" />
          <span class="qm qm--path">
            <template v-for="(n, i) in pathNames" :key="i"><em v-if="i">›</em>{{ n }}</template>
            <template v-if="!pathNames.length">未归属</template>
          </span>
          <span v-for="k in kpNameList" :key="k" class="qm qm--kp"><b>#</b>{{ k }}</span>
        </div>
      </header>

      <el-form :model="form" label-position="top" class="qform">
        <div class="qgrid" :class="`qgrid--${answerSize}`">

          <!-- ── 题目内容 + 属性 ── -->
          <section class="qcard qcard--stem" :class="{ 'is-wide': !isEditable }">
            <header class="qcard__hd"><svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M15 4l5 5L9.5 19.5 4 20l.5-5.5z"/><path d="M15 4l5 5L9.5 19.5 4 20l.5-5.5zM12.5 6.5l5 5M13 20.5h7.5"/></svg><div class="qcard__t"><h4>题目内容</h4><span class="qcard__sub">题干原文</span></div></header>
            <div class="qcard__bd">
              <div v-if="!isEditable" class="qstem">
                <svg class="qstem__q" width="26" height="26" viewBox="0 0 24 24" fill="currentColor"><path d="M4 17.5c0-4.4 1.9-7.6 5.6-9.5l.9 1.4C8.4 10.6 7.5 12 7.4 13.5H10V19H4zM14 17.5c0-4.4 1.9-7.6 5.6-9.5l.9 1.4c-2.1 1.2-3 2.6-3.1 4.1H20V19h-6z"/></svg>
                <p class="qstem__t">{{ stemParts.text }}</p>
                <ul v-if="stemParts.options.length" class="qstem__opts">
                  <li v-for="o in stemParts.options" :key="o.k" :class="{ on: isCorrectOption(o.k) }">
                    <i>{{ o.k }}</i><span>{{ o.t }}</span>
                    <svg v-if="isCorrectOption(o.k)" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>
                  </li>
                </ul>
              </div>
              <el-input v-else v-model="question.stem" class="stem-input q-stem-input" type="textarea" :autosize="{ minRows: 6, maxRows: 16 }" />
              <QuestionFigure v-if="question.figure_url" :figure="{ status: 'ok', url: question.figure_url }" />
            </div>
            <footer v-if="isEditable" class="qattr">
              <div class="qattr__g">
                <span class="qattr__l">题目类型</span>
                <el-radio-group v-model="form.question_type" @change="(val: string) => { saveAnswerCache(prevQuestionType); prevQuestionType = val; onQuestionTypeChange(val) }">
                  <el-radio-button value="SINGLE_CHOICE">单选题</el-radio-button>
                  <el-radio-button value="MULTIPLE_CHOICE">多选题</el-radio-button>
                  <el-radio-button value="FILL_BLANK">填空题</el-radio-button>
                  <el-radio-button value="TRUE_FALSE">判断题</el-radio-button>
                  <el-radio-button value="APPLICATION">应用题</el-radio-button>
                </el-radio-group>
              </div>
              <div class="qattr__g">
                <span class="qattr__l">难度等级</span>
                <el-radio-group v-model="form.difficulty">
                  <el-radio-button value="basic">基础</el-radio-button>
                  <el-radio-button value="advanced">进阶</el-radio-button>
                  <el-radio-button value="challenge">挑战</el-radio-button>
                </el-radio-group>
              </div>
            </footer>
          </section>

          <!-- ── 归属体系：科目 → 年级 → 学期 → 章节 → 知识点（竖向路径）── -->
          <section v-if="isEditable" class="qcard qcard--path">
            <header class="qcard__hd"><svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 3.5l8.5 4.5-8.5 4.5L3.5 8z"/><path d="M12 3.5l8.5 4.5-8.5 4.5L3.5 8zM3.5 12.2L12 16.7l8.5-4.5M3.5 16.2L12 20.7l8.5-4.5"/></svg><div class="qcard__t"><h4>归属体系</h4><span class="qcard__sub">科目 → 知识点</span></div></header>
            <ol class="qpath qpath--edit">
              <li class="qpath__it">
                <span class="qpath__k">科目</span>
                <span v-if="!isEditable" class="qpath__v">{{ selectedSubjectName }}</span>
                <el-select v-else v-model="form.subject_id" @change="onSubjectChange"><el-option v-for="s in subjectOptions" :key="s.id" :label="s.name" :value="s.id" /></el-select>
              </li>
              <li class="qpath__it">
                <span class="qpath__k">年级</span>
                <span v-if="!isEditable" class="qpath__v">{{ selectedGradeName }}</span>
                <el-select v-else v-model="form.grade_id" @change="onGradeChange"><el-option v-for="g in gradeOptions" :key="g.id" :label="g.name" :value="g.id" /></el-select>
              </li>
              <li class="qpath__it">
                <span class="qpath__k">学期</span>
                <span v-if="!isEditable" class="qpath__v">{{ selectedSemesterName }}</span>
                <el-select v-else v-model="form.semester_id" @change="onSemesterChange"><el-option v-for="s in semesterOptions" :key="s.id" :label="s.name" :value="s.id" /></el-select>
              </li>
              <li class="qpath__it">
                <span class="qpath__k">章节</span>
                <span v-if="!isEditable" class="qpath__v">{{ selectedChapterName }}</span>
                <el-select v-else v-model="form.chapter_id" clearable :placeholder="chapterOptions.length === 0 ? '请先选择学期' : '请选择章节'" @change="onChapterChange"><el-option v-for="c in chapterOptions" :key="c.id" :label="c.name" :value="c.id" /></el-select>
              </li>
              <li class="qpath__it">
                <span class="qpath__k">知识点</span>
                <span v-if="!isEditable" class="qpath__v">{{ selectedKnowledgePointNames || '—' }}</span>
                <el-select v-else v-model="form.knowledge_point_ids" multiple class="select-plain-multi" :disabled="knowledgePointOptions.length === 0" :placeholder="knowledgePointOptions.length === 0 ? '请先选择章节' : '请选择知识点（可多选）'">
                  <el-option v-for="kp in knowledgePointOptions" :key="kp.id" :label="kp.name" :value="kp.id" />
                </el-select>
              </li>
            </ol>
          </section>

          <!-- ── 题目答案 ── -->
          <section class="qcard qcard--answer">
            <header class="qcard__hd"><svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M6.5 3.5h11A1.5 1.5 0 0119 5v14a1.5 1.5 0 01-1.5 1.5h-11A1.5 1.5 0 015 19V5a1.5 1.5 0 011.5-1.5z"/><path d="M6.5 3.5h11A1.5 1.5 0 0119 5v14a1.5 1.5 0 01-1.5 1.5h-11A1.5 1.5 0 015 19V5a1.5 1.5 0 011.5-1.5z"/><circle fill="currentColor" stroke="none" cx="9" cy="8.5" r="1.6"/><circle cx="9" cy="12.5" r="1.6"/><circle cx="9" cy="16.5" r="1.6"/><path d="M12.5 8.5H16M12.5 12.5H16M12.5 16.5H15"/></svg><div class="qcard__t"><h4>题目答案</h4><span class="qcard__sub">标准答案</span></div><span class="qcard__hint">{{ answerTypeHint }}</span></header>
            <div class="qcard__bd">

          <!-- 单选题 -->
          <div v-if="form.question_type === 'SINGLE_CHOICE'" class="answer-block">
            <el-form-item label="正确选项">
              <div v-if="!isEditable" class="qopts"><span v-for="o in ['A', 'B', 'C', 'D']" :key="o" class="qopt" :class="{ on: o === form.answer_single }">{{ o }}<svg v-if="o === form.answer_single" width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span></div>
              <el-radio-group v-else v-model="form.answer_single">
                <el-radio value="A">A</el-radio>
                <el-radio value="B">B</el-radio>
                <el-radio value="C">C</el-radio>
                <el-radio value="D">D</el-radio>
              </el-radio-group>
            </el-form-item>
          </div>

          <!-- 多选题 -->
          <div v-else-if="form.question_type === 'MULTIPLE_CHOICE'" class="answer-block">
            <el-form-item label="正确选项">
              <div v-if="!isEditable" class="qopts"><span v-for="o in ['A', 'B', 'C', 'D']" :key="o" class="qopt" :class="{ on: form.answer_multi.includes(o) }">{{ o }}<svg v-if="form.answer_multi.includes(o)" width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span></div>
              <el-checkbox-group v-else v-model="form.answer_multi">
                <el-checkbox value="A">A</el-checkbox>
                <el-checkbox value="B">B</el-checkbox>
                <el-checkbox value="C">C</el-checkbox>
                <el-checkbox value="D">D</el-checkbox>
              </el-checkbox-group>
            </el-form-item>
          </div>

          <!-- 填空题 -->
          <div v-else-if="form.question_type === 'FILL_BLANK'" class="answer-block">
            <el-form-item label="标准答案">
              <ul v-if="!isEditable" class="qblanks">
                <li v-for="(ans, idx) in form.answer_blanks" :key="idx"><i>空 {{ idx + 1 }}</i><span>{{ ans || '—' }}</span></li>
              </ul>
              <div v-else class="key-steps">
                <el-input
                  v-for="(ans, idx) in form.answer_blanks" :key="idx"
                  v-model="form.answer_blanks[idx]"
                  placeholder="填入标准答案"
                  style="margin-bottom:10px"
                >
                  <template #prefix><span style="margin-right:10px">{{ idx + 1 }}.</span></template>
                  <template #suffix>
                    <SvgIcon
                      name="add" :size="15" color="var(--color-primary)"
                      style="cursor:pointer;margin-right:6px"
                      @click="form.answer_blanks.splice(idx + 1, 0, '')"
                    />
                    <SvgIcon
                      v-if="form.answer_blanks.length > 1"
                      name="delete" :size="15" color="var(--red)"
                      style="cursor:pointer"
                      @click="form.answer_blanks.splice(idx, 1)"
                    />
                  </template>
                </el-input>
              </div>
            </el-form-item>
          </div>

          <!-- 判断题 -->
          <div v-else-if="form.question_type === 'TRUE_FALSE'" class="answer-block">
            <el-form-item label="正确答案">
              <span v-if="!isEditable" class="qtf" :class="form.answer_tf ? 'is-true' : 'is-false'">
                <svg v-if="form.answer_tf" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>
                <svg v-else width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>
                {{ form.answer_tf ? '正确（对）' : '错误（错）' }}
              </span>
              <el-radio-group v-else v-model="form.answer_tf">
                <el-radio :value="true">✓ 正确（对）</el-radio>
                <el-radio :value="false">✗ 错误（错）</el-radio>
              </el-radio-group>
            </el-form-item>
          </div>

          <!-- 应用题 -->
          <div v-else-if="form.question_type === 'APPLICATION'" class="answer-block">
            <el-form-item label="最终结论">
              <div v-if="!isEditable" class="qfinal"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg><span>{{ form.answer_final || '—' }}</span></div>
              <el-input
                v-else
                v-model="form.answer_final"
                placeholder="如：x=33，y=9800（人数33人，总价9800钱）"
              />
            </el-form-item>
            <el-form-item label="关键步骤">
              <ol v-if="!isEditable" class="qsteps">
                <li v-for="(step, idx) in form.answer_steps" :key="idx"><i>{{ idx + 1 }}</i><span>{{ step || '—' }}</span></li>
              </ol>
              <div v-else class="key-steps">
                <el-input
                  v-for="(step, idx) in form.answer_steps" :key="idx"
                  v-model="form.answer_steps[idx]"
                  :placeholder="`第 ${idx + 1} 个关键步骤`"
                  style="margin-bottom:10px"
                >
                  <template #prefix><span style="margin-right:10px">{{ idx + 1 }}.</span></template>
                  <template #suffix>
                    <SvgIcon
                      name="add" :size="15" color="var(--color-primary)"
                      style="cursor:pointer;margin-right:6px"
                      @click="form.answer_steps.splice(idx + 1, 0, '')"
                    />
                    <SvgIcon
                      v-if="form.answer_steps.length > 1"
                      name="delete" :size="15" color="var(--red)"
                      style="cursor:pointer"
                      @click="form.answer_steps.splice(idx, 1)"
                    />
                  </template>
                </el-input>
              </div>
            </el-form-item>
          </div>
</div>
          </section>

          <!-- ── 参考解析 ── -->
          <section class="qcard qcard--solution">
            <header class="qcard__hd"><svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 5.5a5 5 0 00-3 9c.5.4.8 1 .8 1.6v.4h4.4v-.4c0-.6.3-1.2.8-1.6a5 5 0 00-3-9z"/><path d="M12 5.5a5 5 0 00-3 9c.5.4.8 1 .8 1.6v.4h4.4v-.4c0-.6.3-1.2.8-1.6a5 5 0 00-3-9zM10 20h4M12 1.8v1M4.6 5l.8.7M19.4 5l-.8.7M2.5 11h1M20.5 11h1"/></svg><div class="qcard__t"><h4>参考解析</h4><span class="qcard__sub">推导过程 · 供 AI 辅导引用</span></div></header>
            <div class="qcard__bd">
              <div v-if="!isEditable" class="q-solution-view">{{ form.solution || '—' }}</div>
              <el-input v-else v-model="form.solution" type="textarea" :autosize="{ minRows: 5, maxRows: 14 }" placeholder="完整解题推导过程，供 AI 辅导引导和 RAG 检索使用..." />
            </div>
          </section>

          <!-- ── 五力训练：雷达图 + 每个维度的权重和训练思路 ── -->
          <section class="qcard qcard--power">
            <header class="qcard__hd"><svg class="qic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l8.6 6.3-3.3 10.2H6.7L3.4 9.3z"/><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 8l4.2 3-1.6 5H9.4l-1.6-5z"/><path d="M12 8l4.2 3-1.6 5H9.4l-1.6-5zM12 3v5M20.6 9.3L16.2 11M17.3 19.5l-2.7-3.5M6.7 19.5L9.4 16M3.4 9.3L7.8 11"/></svg><div class="qcard__t"><h4>五力训练</h4><span class="qcard__sub">权重与训练思路</span></div>
              <span class="qcard__hint">权重合计 {{ weightTotal }} / 10</span>
              <span class="qsum" :class="weightTotal === 10 ? 'is-ok' : 'is-bad'">{{ weightTotal === 10 ? '已配平' : weightTotal > 10 ? `超出 ${weightTotal - 10}` : `还差 ${10 - weightTotal}` }}</span>
            </header>
            <div class="qpower">
              <div ref="radarRef" class="qpower__radar" />
              <ul class="qpower__list">
                <li v-for="p in powers" :key="p" class="qpower__row">
                  <span class="qpower__name"><i :style="{ background: `var(--power-${p.toLowerCase()})` }" />{{ FivePowerLabels[p as FivePower] }}</span>
                  <span class="qpower__bar" :style="{ '--pc': `var(--power-${p.toLowerCase()})` }"><i v-for="n in 10" :key="n" :class="{ on: n <= (form.five_power_weights[p as FivePower] || 0) }" /></span>
                  <span v-if="!isEditable" class="qpower__num wb-mono">{{ form.five_power_weights[p as FivePower] }}</span>
                  <el-input-number v-else v-model="form.five_power_weights[p as FivePower]" :min="0" :max="10" :step="1" :precision="0" controls-position="right" size="small" class="qpower__in" />
                  <p v-if="!isEditable" class="qpower__why">{{ form.five_power_thoughts[p as FivePower] || '—' }}</p>
                  <el-input v-else v-model="form.five_power_thoughts[p as FivePower]" class="qpower__why-in" placeholder="该维度的训练切入点..." size="small" />
                </li>
              </ul>
            </div>
          </section>

          <!-- ── 典型错误：提醒色的提示条 ── -->
          <section class="qerr">
            <svg class="qic qic--warn" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M12 3.8l9 15.6H3z"/><path d="M12 3.8l9 15.6H3zM12 10v4.4M12 16.9v.3"/></svg>
            <div class="qerr__main">
              <h4>典型错误<small>学生最常见的失分点</small></h4>
              <p v-if="!isEditable" class="qerr__txt">{{ form.typical_error || '—' }}</p>
              <el-input v-else v-model="form.typical_error" placeholder="学生最常犯的错误..." />
            </div>
          </section>

        </div>
      </el-form>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { questionApi, knowledgeTreeApi, type KnowledgeTreeNode } from '@/api/questions'
import type { QuestionStatus, QuestionType, FivePower, Difficulty } from '@/types'
import { QuestionStatusLabels, FivePowerLabels } from '@/types'
import QuestionFigure from '@/components/wrong-book/QuestionFigure.vue'
import '@/views/wrong-book/wrongBook.css'
import '@/styles/docPage.scss'

const route  = useRoute()
const router = useRouter()

const loading = ref(false)
const saving  = ref(false)
const question = ref<any>(null)

const powers = ['INSIGHT', 'CONSTRUCT', 'DEDUCE', 'ADAPT', 'MIGRATE'] as const

// ── 知识体系树 ────────────────────────────────────────────────
const rawTree = ref<KnowledgeTreeNode[]>([])

const subjectOptions = computed(() => rawTree.value.map(n => ({ id: n.id, name: n.name })))
const gradeOptions = computed(() => {
  if (!form.subject_id) return []
  return (rawTree.value.find(n => n.id === form.subject_id)?.children ?? []).map(n => ({ id: n.id, name: n.name }))
})
const semesterOptions = computed(() => {
  if (!form.grade_id) return []
  const sub = rawTree.value.find(n => n.id === form.subject_id)
  return ((sub?.children ?? []).find(n => n.id === form.grade_id)?.children ?? []).map(n => ({ id: n.id, name: n.name }))
})
const chapterOptions = computed(() => {
  if (!form.semester_id) return []
  const sub = rawTree.value.find(n => n.id === form.subject_id)
  const grade = (sub?.children ?? []).find(n => n.id === form.grade_id)
  return ((grade?.children ?? []).find(n => n.id === form.semester_id)?.children ?? []).map(n => ({ id: n.id, name: n.name }))
})

const aiKnowledgePoints = ref<{ id: number; name: string }[]>([])
const knowledgePointOptions = computed(() => {
  if (form.chapter_id) {
    const sub = rawTree.value.find(n => n.id === form.subject_id)
    const grade = (sub?.children ?? []).find(n => n.id === form.grade_id)
    const sem = (grade?.children ?? []).find(n => n.id === form.semester_id)
    const ch = (sem?.children ?? []).find(n => n.id === form.chapter_id)
    const kps = (ch?.children ?? []).map(n => ({ id: n.id, name: n.name }))
    if (kps.length > 0) return kps
  }
  return aiKnowledgePoints.value
})

function onSubjectChange()  { form.grade_id = null; form.semester_id = null; form.chapter_id = null; form.knowledge_point_ids = [] }
function onGradeChange()    { form.semester_id = null; form.chapter_id = null; form.knowledge_point_ids = [] }
function onSemesterChange() { form.chapter_id = null; form.knowledge_point_ids = [] }
function onChapterChange()  { form.knowledge_point_ids = [] }

// ── 表单 ─────────────────────────────────────────────────────
const form = reactive({
  subject_id:           null as number | null,
  grade_id:             null as number | null,
  semester_id:          null as number | null,
  chapter_id:           null as number | null,
  knowledge_point_ids:  [] as number[],
  question_type:        'APPLICATION' as QuestionType,
  difficulty:           'basic' as Difficulty,
  answer_single:        'A' as string,
  answer_multi:         [] as string[],
  answer_blanks:        [''] as string[],
  answer_tf:            true as boolean,
  answer_final:         '' as string,
  answer_steps:         [''] as string[],
  solution:             '' as string,
  typical_error:        '' as string,
  five_power_weights:   { INSIGHT: 2, CONSTRUCT: 5, DEDUCE: 2, ADAPT: 1, MIGRATE: 0 } as Record<FivePower, number>,
  five_power_thoughts:  { INSIGHT: '', CONSTRUCT: '', DEDUCE: '', ADAPT: '', MIGRATE: '' } as Record<FivePower, string>,
  migration_directions: [] as string[],
})

const weightTotal = computed(() => Object.values(form.five_power_weights).reduce((s, v) => s + v, 0))

// ── 页面共用的展示用派生数据（页头档案、答案区体量等，与「题目审核 / 详情」页一致）──
const isEditable = computed(() => true)
const answerTypeHint = computed(() => {
  const map: Record<QuestionType, string> = {
    SINGLE_CHOICE:   '单选题 — 标注正确选项字母',
    MULTIPLE_CHOICE: '多选题 — 标注所有正确选项字母',
    FILL_BLANK:      '填空题 — 逐空填写标准答案',
    TRUE_FALSE:      '判断题 — 选择「对」或「错」',
    APPLICATION:     '应用题 — 填写最终结论和关键推导步骤',
  }
  return form.question_type ? map[form.question_type as QuestionType] : ''
})

// ── 可编辑表单（使用 ID）────────────────────────────────────

const selectedKnowledgePointNames = computed(() =>
  form.knowledge_point_ids
    .map(id => knowledgePointOptions.value.find(kp => kp.id === id)?.name ?? '')
    .filter(Boolean)
    .join('、')
)

/** 答案区的体量：选择 / 判断题答案只有一两个字母，用窄卡片；填空中等；应用题有结论和步骤，用宽卡片。解析占剩下的宽度 */
const answerSize = computed(() => (['SINGLE_CHOICE', 'MULTIPLE_CHOICE', 'TRUE_FALSE'].includes(form.question_type) ? 'sm' : form.question_type === 'FILL_BLANK' ? 'md' : 'lg'))

/** 把题干拆成「题目文字」和「选项」：选择题的 A. B. C. D. 选项单独排成两列，并标出正确选项；识别不出来就按原文显示 */
const stemParts = computed(() => {
  const raw = String(question.value?.stem ?? '')
  const marker = /(^|[\s\u3000（(）)])([A-H])[.．、:：]\s*/g
  const hits: { k: string; at: number; end: number }[] = []
  let m: RegExpExecArray | null
  while ((m = marker.exec(raw))) hits.push({ k: m[2], at: m.index + m[1].length, end: m.index + m[0].length })
  // 必须从 A 开始、字母依次递增，且至少 2 个选项，才当作选项处理
  const seq = hits.filter((h, i) => h.k === String.fromCharCode(65 + i))
  if (seq.length < 2 || seq[0].k !== 'A' || seq.length !== hits.length) return { text: raw.trim(), options: [] as { k: string; t: string }[] }
  const options = seq.map((h, i) => ({ k: h.k, t: raw.slice(h.end, seq[i + 1]?.at ?? raw.length).trim() })).filter(o => o.t)
  return { text: raw.slice(0, seq[0].at).trim() || raw.trim(), options }
})
const isCorrectOption = (k: string) =>
  form.question_type === 'SINGLE_CHOICE' ? form.answer_single === k : form.question_type === 'MULTIPLE_CHOICE' ? form.answer_multi.includes(k) : false

const kpNameList = computed(() =>
  form.knowledge_point_ids.map(id => knowledgePointOptions.value.find(kp => kp.id === id)?.name ?? '').filter(Boolean)
)
const selectedSubjectName  = computed(() => subjectOptions.value.find(s => s.id === form.subject_id)?.name  ?? '—')
const selectedGradeName    = computed(() => gradeOptions.value.find(g => g.id === form.grade_id)?.name      ?? '—')
const selectedSemesterName = computed(() => semesterOptions.value.find(s => s.id === form.semester_id)?.name ?? '—')
const selectedChapterName  = computed(() => chapterOptions.value.find(c => c.id === form.chapter_id)?.name  ?? '—')

// 归属路径（用于顶部档案头）：已选到哪一级就显示到哪一级
const pathNames = computed(() => [selectedSubjectName.value, selectedGradeName.value, selectedSemesterName.value, selectedChapterName.value].filter(n => n && n !== '—'))

const questionTypeLabel = computed(() => ({
  SINGLE_CHOICE: '单选题', MULTIPLE_CHOICE: '多选题',
  FILL_BLANK: '填空题', TRUE_FALSE: '判断题', APPLICATION: '应用题',
} as Record<string, string>)[form.question_type] ?? '—')

const difficultyLabel = computed(() => ({
  basic: '基础', advanced: '进阶', challenge: '挑战',
} as Record<string, string>)[form.difficulty] ?? '—')


// ── 详情态：五力权重雷达图 ──────────────────────────────────
const radarRef = ref<HTMLElement>()
let radarChart: echarts.ECharts | undefined

function renderRadar() {
  if (!radarRef.value) { radarChart?.dispose(); radarChart = undefined; return }
  if (radarChart && radarChart.getDom() !== radarRef.value) { radarChart.dispose(); radarChart = undefined }
  if (!radarChart) radarChart = echarts.init(radarRef.value)
  const values = powers.map(p => form.five_power_weights[p as FivePower] ?? 0)
  const css = getComputedStyle(radarRef.value)
  const primary = css.getPropertyValue('--color-primary').trim() || '#608df8'
  const alpha = (hex: string, a: number) => {
    const m = /^#([0-9a-f]{6})$/i.exec(hex)
    if (!m) return hex
    const n = parseInt(m[1], 16)
    return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`
  }
  const dotRich = Object.fromEntries(powers.map(p => [
    `dot_${p}`, { width: 6, height: 6, borderRadius: 3, backgroundColor: css.getPropertyValue(`--power-${p.toLowerCase()}`).trim() || '#608df8' },
  ]))
  radarChart.setOption({
    backgroundColor: 'transparent',
    radar: {
      indicator: powers.map((p, i) => ({ name: `${FivePowerLabels[p as FivePower]}  ${values[i]}`, max: 10, key: p })),
      radius: 112,
      splitNumber: 5,
      axisName: {
        color: primary,
        fontSize: 13,
        formatter: (name: string, indicator: any) => `{dot_${indicator.key}|}  ${name}`,
        rich: dotRich,
      },
      splitLine: { lineStyle: { color: alpha(primary, 0.22) } },
      splitArea: { areaStyle: { color: [alpha(primary, 0.02), alpha(primary, 0.06)] } },
      axisLine: { lineStyle: { color: alpha(primary, 0.3) } },
    },
    series: [{
      type: 'radar',
      symbolSize: 6,
      data: [{ value: values, name: '五力训练权重', itemStyle: { color: primary }, lineStyle: { color: primary, width: 2 }, areaStyle: { color: alpha(primary, 0.25) } }],
    }],
  })
}

watch([radarRef, () => form.five_power_weights], () => nextTick(renderRadar), { deep: true, flush: 'post' })
const onResize = () => radarChart?.resize()
window.addEventListener('resize', onResize)
// 切换亮/暗主题时按新的主题色重绘
const themeObserver = new MutationObserver(() => renderRadar())
themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
onBeforeUnmount(() => { window.removeEventListener('resize', onResize); themeObserver.disconnect(); radarChart?.dispose() })


let prevQuestionType = form.question_type

const answerCache: Record<string, {
  answer_single?: string
  answer_multi?: string[]
  answer_blanks?: string[]
  answer_tf?: boolean
  answer_final?: string
  answer_steps?: string[]
}> = {}

function saveAnswerCache(type: string) {
  answerCache[type] = {
    answer_single: form.answer_single,
    answer_multi:  [...form.answer_multi],
    answer_blanks: [...form.answer_blanks],
    answer_tf:     form.answer_tf,
    answer_final:  form.answer_final,
    answer_steps:  [...form.answer_steps],
  }
}

function onQuestionTypeChange(newType: string) {
  const cached = answerCache[newType]
  if (cached) {
    if (cached.answer_single !== undefined) form.answer_single = cached.answer_single
    if (cached.answer_multi  !== undefined) form.answer_multi  = [...cached.answer_multi]
    if (cached.answer_blanks !== undefined) form.answer_blanks = [...cached.answer_blanks]
    if (cached.answer_tf     !== undefined) form.answer_tf     = cached.answer_tf
    if (cached.answer_final  !== undefined) form.answer_final  = cached.answer_final
    if (cached.answer_steps  !== undefined) form.answer_steps  = [...cached.answer_steps]
  } else {
    form.answer_single = 'A'; form.answer_multi = []; form.answer_blanks = ['']
    form.answer_tf = true; form.answer_final = ''; form.answer_steps = ['']
  }
}

function deserializeAnswer(answer: any) {
  if (!answer) return
  form.question_type = answer.type as QuestionType
  if (answer.type === 'SINGLE_CHOICE')   form.answer_single = answer.correct
  if (answer.type === 'MULTIPLE_CHOICE') form.answer_multi  = [...(answer.correct ?? [])]
  if (answer.type === 'FILL_BLANK')      form.answer_blanks = answer.correct?.length ? [...answer.correct] : ['']
  if (answer.type === 'TRUE_FALSE')      form.answer_tf     = answer.correct
  if (answer.type === 'APPLICATION') {
    form.answer_final = answer.final_answer ?? ''
    form.answer_steps = answer.key_steps?.length ? [...answer.key_steps] : ['']
  }
}

function serializeAnswer() {
  const t = form.question_type
  if (t === 'SINGLE_CHOICE')   return { type: t, correct: form.answer_single }
  if (t === 'MULTIPLE_CHOICE') return { type: t, correct: [...form.answer_multi] }
  if (t === 'FILL_BLANK')      return { type: t, correct: form.answer_blanks.filter(Boolean), accept_range: null }
  if (t === 'TRUE_FALSE')      return { type: t, correct: form.answer_tf }
  if (t === 'APPLICATION')     return { type: t, final_answer: form.answer_final, key_steps: form.answer_steps.filter(Boolean) }
}

// 迁移方向 tag 输入
const mdInputVisible = ref(false)
const mdInput = ref('')
const mdInputRef = ref<HTMLInputElement>()
function showMdInput() { mdInputVisible.value = true; nextTick(() => mdInputRef.value?.focus()) }
function addMigrationDir() {
  if (mdInput.value.trim()) form.migration_directions.push(mdInput.value.trim())
  mdInputVisible.value = false; mdInput.value = ''
}

// ── 初始化 ───────────────────────────────────────────────────
onMounted(async () => {
  loading.value = true
  try {
    const [raw, treeRes] = await Promise.all([
      questionApi.getOne(Number(route.params.id)),
      knowledgeTreeApi.getTree(),
    ])
    rawTree.value = treeRes.tree
    question.value = raw

    form.subject_id          = (raw as any).subject_id  ?? null
    form.grade_id            = (raw as any).grade_id    ?? null
    form.semester_id         = (raw as any).semester_id ?? null
    form.chapter_id          = (raw as any).chapter_id  ?? null
    form.knowledge_point_ids = [...((raw as any).knowledge_point_ids ?? [])].map(Number).filter(Boolean)
    aiKnowledgePoints.value  = ((raw as any).knowledge_points ?? []).map((kp: any) => ({ id: Number(kp.id), name: kp.name }))
    form.difficulty          = ((raw as any).difficulty ?? 'basic') as Difficulty
    form.solution            = (raw as any).solution      ?? ''
    form.typical_error       = (raw as any).common_error  ?? ''
    form.migration_directions = [...((raw as any).transfer_direction ?? [])]
    if ((raw as any).five_power_weights) Object.assign(form.five_power_weights, (raw as any).five_power_weights)
    if ((raw as any).power_solutions)    Object.assign(form.five_power_thoughts, (raw as any).power_solutions)
    deserializeAnswer((raw as any).answer)
  } finally { loading.value = false }
})

// ── 构建 payload ─────────────────────────────────────────────
function buildPayload() {
  return {
    stem:                form.solution !== undefined ? question.value?.stem : undefined,
    subject_id:          form.subject_id!,
    grade_id:            form.grade_id!,
    semester_id:         form.semester_id!,
    chapter_id:          form.chapter_id ?? undefined as any,
    knowledge_point_ids: [...form.knowledge_point_ids],
    question_type:       form.question_type,
    answer:              serializeAnswer() as any,
    difficulty:          form.difficulty,
    solution:            form.solution,
    common_error:        form.typical_error,
    power_solutions:     { ...form.five_power_thoughts },
    five_power_weights:  { ...form.five_power_weights },
    transfer_directions: [...form.migration_directions],
  }
}

// ── 保存（不改变状态）────────────────────────────────────────
async function handleSave() {
  if (!form.subject_id || !form.grade_id || !form.semester_id) {
    ElMessage.warning('请选择科目、年级和学期')
    return
  }
  saving.value = true
  try {
    await questionApi.updateFull(Number(route.params.id), {
      ...buildPayload(),
      stem: question.value?.stem,
    })
    ElMessage.success('保存成功')
    router.push('/questions')
  } finally { saving.value = false }
}

// ── 保存并启用 ────────────────────────────────────────────────
async function handleSaveAndActivate() {
  if (!form.subject_id || !form.grade_id || !form.semester_id) {
    ElMessage.warning('请选择科目、年级和学期')
    return
  }
  if (weightTotal.value !== 10) {
    const sum = weightTotal.value
    ElMessage.warning(`五力权重合计为 ${sum} 分（需为 10 分），请调整后再启用`)
    return
  }
  saving.value = true
  try {
    await questionApi.updateFull(Number(route.params.id), {
      ...buildPayload(),
      stem: question.value?.stem,
    })
    await questionApi.activate(Number(route.params.id))
    ElMessage.success('保存成功，题目已启用')
    router.push('/questions')
  } finally { saving.value = false }
}
</script>

<style lang="scss" scoped>
// ── 隐藏页面滚动条 ────────────────────────────────────────────
.page-root {
  scrollbar-width: none;
  &::-webkit-scrollbar { display: none; }
}

// ── 顶部操作栏 ───────────────────────────────────────────────
.form-topbar {
  display: flex;
  align-items: center;
  gap: 10px;
}

// ── 返回按钮 ─────────────────────────────────────────────────
.section-block {
  padding: 5px 15px 15px;
  margin-bottom: 10px;
  border-radius: 4px !important;
  box-shadow: none !important;
  border: 1px solid rgba(96, 141, 248, 0.15) !important;

}

.sub-section-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-2);
  padding: 0;
  margin-bottom: 5px;
  display: flex;
  align-items: center;
  gap: 10px;

  [data-theme="dark"] & { color: #ffffff; }
}

.belongs-row {
  display: flex;
  flex-wrap: nowrap;

  .el-form-item {
    flex: 1;
    margin-bottom: 10px;
  }
}

:deep(.chapter-form-item .el-form-item__content) {
  height: 30px !important;
  line-height: 30px !important;
}

// 统一子模块内容背景容器
.section-content,
.answer-block {
  background: var(--bg-muted);
  border-radius: 4px;
  padding: 10px 10px 10px 0;
  margin-bottom: 12px;

  // 内部表单项间距 10px，最后一项去除 margin 避免与 padding-bottom 叠加
  :deep(.el-form-item) {
    margin-bottom: 10px;
  }
  :deep(.el-form-item:last-child) {
    margin-bottom: 0;
  }
}

.section-content,
.answer-block {
  padding: 15px 15px 15px 0;
}

// 五力训练权重：上内边距为 8px
.section-content.weights-content {
  padding-top: 8px;
}

.answer-hint {
  font-size: 12px;
  color: var(--text-3);
  margin-top: 6px;
}

.fill-blank-answers {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.fill-blank-item {
  display: flex;
  align-items: center;
  gap: 10px;
}

.fill-blank-label {
  font-size: 12.5px;
  color: var(--text-2);
  font-weight: 500;
  white-space: nowrap;
}

.key-steps {
  display: flex;
  flex-direction: column;
  width: 100%;

  :deep(.el-input:last-child) {
    margin-bottom: 0 !important;
  }
}

.key-step-item {
  display: flex;
  align-items: center;
  gap: 10px;
}

.weight-total {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: var(--r-pill);

  &--ok  { background: var(--green-dim); color: var(--green); }
  &--err { background: var(--red-dim);   color: var(--red); }
}

// 与「测试题管理-答案配置」的五力权重配置（.weights-row / .weight-item）保持一致
.power-weights-grid {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

:deep(.power-weight-item .el-input__inner) {
  text-align: left !important;
}

.power-weight-item {
  display: flex;
  flex-direction: column;
  gap: 5px;
  align-items: center;

  &__label {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 13px;
    font-weight: 500;
    color: var(--text-2);
    white-space: nowrap;
  }
}

.power-weight-val {
  width: 90px !important;
}

.power-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;

  &--INSIGHT   { background: var(--power-insight); }
  &--CONSTRUCT { background: var(--power-construct); }
  &--DEDUCE    { background: var(--power-deduce); }
  &--ADAPT     { background: var(--power-adapt); }
  &--MIGRATE   { background: var(--power-migrate); }
}

.thoughts-grid {
  // background/padding 由 .section-content 提供
}

.tag-area {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  min-height: 32px;
}
</style>

<style>
/* 「题目详情」子模块：右上 / 右下两个角各一团云晕（与训练题详情页一致）。
   云晕用固定大小的椭圆（480px × 260px），不会被拉成长带；渐变尺寸里不能用 min() / max()（浏览器会判整条 background 无效）。
   不加 scoped：选择器要从 html / .content-area 开头，才压得过 style.scss 里的全局玻璃面板规则。 */
html[data-theme="dark"] .content-area .page-root.archived-edit .section-block.detail-block {
  background:
    radial-gradient(ellipse 480px 260px at 100% 0%, rgba(214, 220, 255, 0.14), transparent 72%),
    radial-gradient(ellipse 480px 260px at 104% 106%, rgba(150, 160, 240, 0.11), transparent 72%),
    linear-gradient(160deg, rgba(26, 30, 56, 0.62), rgba(12, 14, 28, 0.74)) !important;
}
html[data-theme="light"] .content-area .page-root.archived-edit .section-block.detail-block {
  background:
    radial-gradient(ellipse 480px 260px at 100% 0%, rgba(94, 141, 249, 0.17), transparent 72%),
    radial-gradient(ellipse 480px 260px at 104% 106%, rgba(94, 141, 249, 0.08), transparent 72%),
    rgba(255, 255, 255, 0.74) !important;
}
</style>
