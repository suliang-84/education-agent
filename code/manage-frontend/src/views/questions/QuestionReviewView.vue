<template>
  <div class="page-root" :class="{ 'is-detail': question && !isEditable }" v-loading="loading">

    <!-- ── 顶部操作栏 ── -->
    <div class="form-topbar">
      <el-button @click="goBack">← 返回</el-button>
      <div style="flex:1" />
      <template v-if="question?.status === 'pending_review'">
        <el-button @click="openReject" :loading="saving">
          <SvgIcon v-if="!saving" name="reject_result" :size="14" style="margin-right:4px" />
          驳回结果
        </el-button>
        <el-button @click="handleSaveReview" :loading="saving">
          <SvgIcon v-if="!saving" name="save_result" :size="14" style="margin-right:4px" />
          保存结果
        </el-button>
        <button class="btn-pink" type="button" @click="handlePublish" :disabled="saving">
          <SvgIcon name="deploy" :size="13" style="margin-right:4px" />
          保存并发布上线
        </button>
      </template>
    </div>

    <div v-if="question" class="qpage surface">

      <!-- ══ 题目档案头：这道题是什么、属于哪里、难不难——一眼看全，编辑时随下面的修改实时更新 ══ -->
      <header class="qh">
        <div class="qh__top">
          <svg v-if="isEditable" class="qh__ic" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9z"/><path d="M10.5 4l1.9 5.1L17.5 11l-5.1 1.9L10.5 18l-1.9-5.1L3.5 11l5.1-1.9zM18 3.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7zM18.5 15.5l.6 1.5 1.5.6-1.5.6-.6 1.5-.6-1.5-1.5-.6 1.5-.6z"/></svg>
          <svg v-else class="qh__ic" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path fill="currentColor" fill-opacity="0.22" stroke="none" d="M5 3.5h8.5L18 8v4.5A6 6 0 0010.5 20H5z"/><path d="M13.5 3.5H5V20h5.5M13.5 3.5V8H18M13.5 3.5L18 8M8 9.5h3M8 13h2.2"/><circle cx="16" cy="16.5" r="3.4"/><path d="M18.6 19.2L21 21.5"/></svg>
          <h3 class="qh__title">{{ isEditable ? '大模型分析结果' : '题目详情' }}</h3>
          <div class="qh__right">
            <span v-if="isEditable" class="qh__hint"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8zM18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/></svg>所有字段均可修改，确认无误后再发布</span>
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

    <!-- ── 驳回弹窗 ── -->
    <el-dialog v-model="rejectDialogVisible" title="填写驳回意见" width="540px" :close-on-click-modal="false">
      <div style="font-size:13.5px;color:var(--text-2);margin-bottom:14px;line-height:1.6">
        驳回后题目将回到草稿状态，驳回意见会保存。返回列表后手动点击「AI 分析」，驳回意见将自动携带给大模型。
      </div>
      <el-input
        v-model="rejectReason"
        type="textarea"
        :rows="5"
        placeholder="请描述分析结果中的问题，例如：五力权重分配不合理，推演力权重偏低，该题主要考查推演力，应将推演力权重提升至5分以上..."
      />
      <template #footer>
        <el-button @click="rejectDialogVisible = false">取消</el-button>
        <el-button type="danger" :loading="saving" :disabled="!rejectReason.trim()" @click="handleReject">
          提交驳回
        </el-button>
      </template>
    </el-dialog>

  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { questionApi, knowledgeTreeApi, type KnowledgeTreeNode } from '@/api/questions'
import type { QuestionStatus, QuestionType, FivePower, Difficulty } from '@/types'
import { QuestionStatusLabels, FivePowerLabels } from '@/types'

const route  = useRoute()
const router = useRouter()

const loading = ref(false)
const saving  = ref(false)
const question = ref<any>(null)

const rejectDialogVisible = ref(false)
const rejectReason = ref('')

const powers = ['INSIGHT', 'CONSTRUCT', 'DEDUCE', 'ADAPT', 'MIGRATE'] as const

// ── 知识体系树（用于下拉选项）────────────────────────────────
const allNodes = ref<KnowledgeTreeNode[]>([])

// 使用树原始结构（有父子关系），不用扁平 map，避免 ID 冲突
const rawTree = ref<KnowledgeTreeNode[]>([])

const subjectOptions = computed(() =>
  rawTree.value.map(n => ({ id: n.id, name: n.name }))
)
const gradeOptions = computed(() => {
  if (!form.subject_id) return []
  const sub = rawTree.value.find(n => n.id === form.subject_id)
  return (sub?.children ?? []).map(n => ({ id: n.id, name: n.name }))
})
const semesterOptions = computed(() => {
  if (!form.grade_id) return []
  const sub = rawTree.value.find(n => n.id === form.subject_id)
  const grade = (sub?.children ?? []).find(n => n.id === form.grade_id)
  return (grade?.children ?? []).map(n => ({ id: n.id, name: n.name }))
})

const chapterOptions = computed(() => {
  if (!form.semester_id) return []
  const sub = rawTree.value.find(n => n.id === form.subject_id)
  const grade = (sub?.children ?? []).find(n => n.id === form.grade_id)
  const sem = (grade?.children ?? []).find(n => n.id === form.semester_id)
  return (sem?.children ?? []).map(n => ({ id: n.id, name: n.name }))
})

// AI 分析返回的知识点列表（含 id+name），用于树查找失败时兜底
const aiKnowledgePoints = ref<{ id: number; name: string }[]>([])

const knowledgePointOptions = computed(() => {
  if (form.chapter_id) {
    const sub = rawTree.value.find(n => n.id === form.subject_id)
    const grade = (sub?.children ?? []).find(n => n.id === form.grade_id)
    const sem = (grade?.children ?? []).find(n => n.id === form.semester_id)
    const ch = (sem?.children ?? []).find(n => n.id === form.chapter_id)
    const treeKPs = (ch?.children ?? []).map(n => ({ id: n.id, name: n.name }))
    if (treeKPs.length > 0) return treeKPs
  }
  // 兜底：树中取不到该章节下的知识点时，使用 AI 返回的知识点列表
  return aiKnowledgePoints.value
})

function onSubjectChange() {
  form.grade_id = null
  form.semester_id = null
  form.chapter_id = null
  form.knowledge_point_ids = []
}
function onGradeChange() {
  form.semester_id = null
  form.chapter_id = null
  form.knowledge_point_ids = []
}
function onSemesterChange() {
  form.chapter_id = null
  form.knowledge_point_ids = []
}
function onChapterChange() {
  form.knowledge_point_ids = []
}

// ── 页面标题 / 可编辑状态 ─────────────────────────────────────
const isEditable = computed(() => question.value?.status === 'pending_review')

const pageTitle = computed(() => {
  const s = question.value?.status
  if (s === 'pending_review') return '审核分析结果'
  if (s === 'published')      return '查看题目详情'
  if (s === 'archived')       return '查看已归档题目'
  return '题目详情'
})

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

const migrationDisplayText = computed(() => form.migration_directions.join('、') || '—')

// 记录上一个题型，用于切换前保存缓存
let prevQuestionType = form.question_type

// 各题型答案缓存，切换题型时保存当前答案，切回时恢复
const answerCache: Record<string, {
  answer_single?: string
  answer_multi?: string[]
  answer_blanks?: string[]
  answer_tf?: boolean
  answer_final?: string
  answer_steps?: string[]
}> = {}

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
    // 第一次切换到该题型，初始化默认值
    form.answer_single = 'A'
    form.answer_multi  = []
    form.answer_blanks = ['']
    form.answer_tf     = true
    form.answer_final  = ''
    form.answer_steps  = ['']
  }
}

// 在题型切换前保存当前答案到缓存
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
  return undefined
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

onMounted(async () => {
  loading.value = true
  try {
    const [raw, treeRes] = await Promise.all([
      questionApi.getOne(Number(route.params.id)),
      knowledgeTreeApi.getTree(),
    ])

    rawTree.value = treeRes.tree
    allNodes.value = flattenTree(treeRes.tree)

    question.value = raw
    const ana = (raw as any).latest_analysis

    // 优先使用 latest_analysis 的 ai_* 字段，回退到题目已确认字段
    // 注意：接口返回的是嵌套对象（ai_subject.id），而非平铺 ID 字段
    form.subject_id          = ana?.ai_subject?.id  ?? ana?.ai_subject_id  ?? (raw as any).subject_id  ?? null
    form.grade_id            = ana?.ai_grade?.id    ?? ana?.ai_grade_id    ?? (raw as any).grade_id    ?? null
    form.semester_id         = ana?.ai_semester?.id ?? ana?.ai_semester_id ?? (raw as any).semester_id ?? null
    form.chapter_id          = ana?.ai_chapter?.id  ?? ana?.ai_chapter_id  ?? (raw as any).chapter_id  ?? null
    form.knowledge_point_ids = [...(ana?.ai_knowledge_point_ids ?? (raw as any).knowledge_point_ids ?? [])].map(Number).filter(Boolean)
    aiKnowledgePoints.value  = (ana?.ai_knowledge_points ?? []).map((kp: any) => ({ id: Number(kp.id), name: kp.name }))
    form.question_type       = (ana?.ai_question_type ?? (raw as any).question_type ?? 'APPLICATION') as QuestionType
    form.difficulty          = (ana?.ai_difficulty   ?? (raw as any).difficulty   ?? 'basic') as Difficulty
    form.solution            = ana?.ai_solution      ?? (raw as any).solution      ?? ''
    form.typical_error       = ana?.ai_common_error  ?? (raw as any).common_error  ?? ''
    form.migration_directions = [...(ana?.ai_transfer_directions ?? (raw as any).transfer_direction ?? [])]

    if (ana?.ai_five_power_weights)
      Object.assign(form.five_power_weights, ana.ai_five_power_weights)
    else if ((raw as any).five_power_weights)
      Object.assign(form.five_power_weights, (raw as any).five_power_weights)

    if (ana?.ai_power_solutions)
      Object.assign(form.five_power_thoughts, ana.ai_power_solutions)
    else if ((raw as any).power_solutions)
      Object.assign(form.five_power_thoughts, (raw as any).power_solutions)

    deserializeAnswer(ana?.ai_answer ?? (raw as any).answer)
  } finally { loading.value = false }
})

function flattenTree(nodes: KnowledgeTreeNode[]): KnowledgeTreeNode[] {
  const result: KnowledgeTreeNode[] = []
  function walk(arr: KnowledgeTreeNode[]) {
    for (const n of arr) {
      result.push(n)
      if (n.children?.length) walk(n.children)
    }
  }
  walk(nodes ?? [])
  return result
}

function buildPayload() {
  return {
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

// ── 保存（仅保存当前编辑内容，不改变题目状态）──────────────────
async function handleSaveReview() {
  saving.value = true
  try {
    await questionApi.saveReview(Number(route.params.id), {
      ...buildPayload(),
      stem: question.value?.stem,
    })
    ElMessage.success('保存成功')
    router.push('/questions/entry')
  } finally { saving.value = false }
}

// 返回：以进入时的来源（?from=entry|list）为准，侧栏高亮也用同一个来源；
//   没有来源（直接打开链接）时：待审核题目属于「训练题录入」流程，其余属于训练题管理
function goBack() {
  const from = route.query.from
  if (from === 'entry') return router.push('/questions/entry')
  if (from === 'list') return router.push('/questions')
  router.push(question.value?.status === 'pending_review' ? '/questions/entry' : '/questions')
}

// ── 发布 ─────────────────────────────────────────────────────
async function handlePublish() {
  if (weightTotal.value !== 10) {
    const sum = weightTotal.value
    ElMessage.warning(`五力权重合计为 ${sum} 分（需为 10 分），请调整后再发布`)
    return
  }
  if (!form.subject_id || !form.grade_id || !form.semester_id) {
    ElMessage.warning('请选择科目、年级和学期')
    return
  }
  await ElMessageBox.confirm(
    '确认发布此题目？发布后将触发向量化索引，题目将参与学生训练推荐。',
    '确认发布',
    { confirmButtonText: '确认发布', cancelButtonText: '取消', type: 'info' }
  )
  saving.value = true
  try {
    const payload = buildPayload()
    // 先保存当前编辑内容，再发布
    await questionApi.saveReview(Number(route.params.id), { ...payload, stem: question.value?.stem })
    await questionApi.publish(Number(route.params.id), payload)
    ElMessage.success('题目已发布')
    router.push('/questions')
  } finally { saving.value = false }
}

// ── 驳回 ─────────────────────────────────────────────────────
function openReject() {
  rejectReason.value = ''
  rejectDialogVisible.value = true
}

async function handleReject() {
  if (!rejectReason.value.trim()) return
  saving.value = true
  try {
    await questionApi.reject(Number(route.params.id), { rejection_reason: rejectReason.value })
    rejectDialogVisible.value = false
    ElMessage.success('驳回成功，题目已回到草稿状态，请返回列表手动触发重新分析')
    router.push('/questions/entry')   // 草稿属于「训练题录入」流程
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

.stem-display {
  font-size: 14px;
  color: var(--text-1);
  line-height: 1.75;
  background: var(--bg-muted);
  border-radius: 4px;
  padding: 14px 16px;
  white-space: pre-wrap;
  word-break: break-word;

  [data-theme="dark"] & {
    background: #282b31;
    color: #ffffff;
  }
}

.edit-hint {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  color: var(--indigo);
  font-weight: 400;
}

.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: var(--r-pill);
  border: 1.5px solid;

  &--draft          { background: var(--amber-dim);   color: var(--amber);  border-color: var(--amber-border); }
  &--analyzing      { background: var(--indigo-light); color: var(--indigo); border-color: var(--indigo-border); }
  &--pending_review { background: var(--purple-dim);  color: var(--purple); border-color: var(--purple-border); }
  &--published      { background: var(--green-dim);   color: var(--green);  border-color: var(--green-border); }
  &--archived       { background: var(--bg-muted);    color: var(--text-3); border-color: var(--border-hover); }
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

.sub-section-hint {
  font-size: 11.5px;
  font-weight: 400;
  color: var(--text-3);
  text-transform: none;
  letter-spacing: 0;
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

  // 最后一个输入框去除 margin，避免与容器 padding-bottom 叠加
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
  // background/border-radius/padding 由 .section-content 提供
}

.tag-area {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  min-height: 32px;
}

// ── 纯文本展示（外观与 disabled input 一致）──────────────────
.plain-value {
  display: block;
  width: 100%;
  height: 30px;
  line-height: 28px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--text-1);
  background: var(--bg-surface);
  border: 1px solid rgba(220, 224, 234, 1);
  border-radius: 4px;
  box-sizing: border-box;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;

  [data-theme="dark"] & {
    background: var(--bg-muted);
    border-color: rgba(255, 255, 255, 0.10);
  }
}

// 多行文本展示（textarea 场景）
.plain-value-area {
  display: block;
  width: 100%;
  min-height: 110px;
  padding: 8px 10px;
  font-size: 13px;
  color: var(--text-1);
  background: var(--bg-surface);
  border: 1px solid rgba(220, 224, 234, 1);
  border-radius: 4px;
  box-sizing: border-box;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;

  [data-theme="dark"] & {
    background: var(--bg-muted);
    border-color: rgba(255, 255, 255, 0.10);
  }
}

// 应用题关键步骤只读展示
.plain-steps {
  display: flex;
  flex-direction: column;
  width: 100%;
}

// ── 覆盖 EP CSS 变量 ─────────────────────────────────────────
:deep(.el-form) {
  --el-disabled-text-color: var(--text-1);
  --el-disabled-bg-color: var(--bg-muted);
  --el-disabled-border-color: var(--border);
  --el-color-primary: var(--color-primary);
}

// ── 详情（只读）态：去除 hover 效果，cursor 改为默认箭头 ──────
// 只在详情态生效；编辑态（待审核可修改）的输入框保持正常的悬停 / 光标反馈，与「训练题管理 → 编辑」页一致
// cursor
.is-detail :deep(.el-input__wrapper),
.is-detail :deep(.el-select__wrapper),
.is-detail :deep(.el-textarea__inner),
.is-detail :deep(.el-input-number) {
  cursor: default !important;
  * { cursor: default !important; }
}

// input/select hover（亮主题）：维持基础边框色，不变蓝
.is-detail :deep(.el-input__wrapper:hover:not(.is-focus)) {
  border-color: rgba(220, 224, 234, 1) !important;
  box-shadow: none !important;
}
.is-detail :deep(.el-select__wrapper.is-hovering:not(.is-focused)) {
  box-shadow: 0 0 0 1px rgba(220, 224, 234, 1) inset !important;
}
.is-detail :deep(.el-select .el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px rgba(220, 224, 234, 1) inset !important;
  border-color: rgba(220, 224, 234, 1) !important;
}
// textarea hover（亮主题）
.is-detail :deep(.el-textarea__inner:hover) {
  border-color: rgba(220, 224, 234, 1) !important;
}

// input/select hover（暗主题）：维持暗主题基础边框色
[data-theme="dark"] .page-root.is-detail :deep(.el-input__wrapper:hover:not(.is-focus)) {
  border-color: rgba(255, 255, 255, 0.10) !important;
}
[data-theme="dark"] .page-root.is-detail :deep(.el-select__wrapper.is-hovering:not(.is-focused)) {
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.10) inset !important;
}
[data-theme="dark"] .page-root.is-detail :deep(.el-select .el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.10) inset !important;
  border-color: rgba(255, 255, 255, 0.10) !important;
}
// textarea hover（暗主题）
[data-theme="dark"] .page-root.is-detail :deep(.el-textarea__inner:hover) {
  border-color: rgba(255, 255, 255, 0.10) !important;
}

// ── disabled：文字颜色（textarea / input）────────────────────
:deep(.el-textarea.is-disabled .el-textarea__inner) {
  color: var(--text-1) !important;
  -webkit-text-fill-color: var(--text-1) !important;
}
:deep(.el-input.is-disabled .el-input__inner),
:deep(.el-input-number.is-disabled .el-input__inner) {
  -webkit-text-fill-color: var(--text-1) !important;
}

// ── disabled radio/checkbox cursor ──────────────────────────────
:deep(.el-radio.is-disabled .el-radio__input),
:deep(.el-checkbox.is-disabled .el-checkbox__input) {
  cursor: default !important;
}
:deep(.el-radio.is-disabled),
:deep(.el-checkbox.is-disabled) {
  cursor: default !important;
}

// ── 知识点 select disabled：去除 tag 盒子样式 ────────────────
:deep(.el-select.is-disabled .el-tag) {
  background: transparent !important;
  border-color: transparent !important;
  color: var(--text-1) !important;
  padding: 0 2px !important;
  height: 22px !important;
  line-height: 22px !important;
  .el-tag__content { color: var(--text-1) !important; }
  .el-tag__close { display: none !important; }
}

// ── 详情（只读）模式：文档式排版，与编辑态的输入框外观明确区分 ──
.is-detail {
  // 子模块沿用全局玻璃面板：云晕底 + 随机位置的边框高亮（每次渲染各子模块各自随机，见 utils/edgeHighlight.ts）。
  // 原先这里有一条固定在左侧的 3px 主色边框，会让高亮位置固定，已去掉
  .section-block {
    position: relative;
  }

  // 题目内容：与后台学生「摘要」页的「学习信息摘要」文本框同样式——深色底、等宽字体、白字
  .stem-display {
    background: #1E2030;
    border-radius: 4px;
    padding: 16px 18px;
    font-family: var(--font-mono);
    font-size: 12.5px;
    line-height: 1.7;
    color: #ffffff;
    white-space: pre-wrap;
    word-break: break-word;
    // 暗色主题与摘要页「学习信息摘要」文本框完全一致（#1E2030 + 白字，不单独换底色）；
    // 亮色主题改为浅灰底 + 深色字，不再是深色块
    [data-theme="light"] & {
      background: var(--bg-muted);
      color: var(--text-1);
    }
  }

  // 子模块纵向节奏统一为 10px：
  // 子标题 → 子内容 → 分割线 → 下一个子标题；子内容内各项之间同为 10px
  // 文字框尽量贴合文字：标题 / 标签 / 只读值统一 22px 行高，
  // 这样「10px」就是文字与文字之间的实际视觉间距，而不是各自 20/30px 框之间的间距
  .sub-section-title {
    margin: 0 0 10px;
    height: 22px;
    line-height: 22px;
  }

  :deep(.el-form-item__label),
  :deep(.el-form-item__content) {
    height: auto !important;
    min-height: 22px;
    line-height: 22px !important;
  }

  // 虚线置于每个子模块内容的底部（最后一个子模块除外）
  .section-content,
  .answer-block {
    background: transparent;
    padding: 0 0 10px;
    margin: 0 0 10px;
    border-bottom: 1px dashed rgba(94, 141, 249, 0.40);
    [data-theme="dark"] & { border-bottom-color: rgba(255, 255, 255, 0.20); }

    &:last-child { border-bottom: none; padding-bottom: 0; margin-bottom: 0; }
  }

  // 去掉输入框外观，只保留文字
  .plain-value,
  .plain-value-area {
    height: auto;
    min-height: 0;
    line-height: 1.7;
    padding: 0;
    background: transparent;
    border: none;
    font-weight: 500;
    white-space: normal;
    overflow: visible;
    [data-theme="dark"] & { background: transparent; border: none; }
  }

  :deep(.el-form-item__label) { color: var(--text-3); font-weight: 400; }
  .weights-radar { width: 420px; max-width: 100%; height: 216px; margin-right: auto; }
  .belongs-row { margin-bottom: 10px; .el-form-item { margin-bottom: 0; } }

  // 步骤逐条之间 10px（行内 margin-bottom），最后一条不留，避免与子内容底部 10px 叠加成 20px
  .plain-steps .plain-value:last-child { margin-bottom: 0 !important; }

  // 题目属性与「归属体系」同一栅格：每列 20%（科目:年级:学期:章节 = 1:1:1:2），
  // 使「难度等级」与上方「年级」在 x 轴方向对齐
  .attr-row {
    flex-wrap: nowrap;
    margin: 0 !important;
    .el-col {
      flex: 0 0 20%;
      max-width: 20%;
      padding: 0 !important;
    }
  }
}

// ═══════════════════════════════════════════════════════════════
// 题目详情 / 审核结果页
//   设计原则：少框、多留白。
//   · 整页只有一个容器；模块之间不再各套一个盒子，而是用留白和一条细分割线隔开（像一份排得好的文档）
//   · 模块标题的图标不加边框 / 底座，按内容画成线性双色图标（纸笔、层级树、答题卡、灯泡、五边形雷达、警示三角）
//   · 属性（题型、难度、归属、知识点）在页头排成一行文字，不做成一个个方块标签
//   · 编辑时的输入框改成淡底无边框，聚焦才出现主题色描边
// ═══════════════════════════════════════════════════════════════
.qpage { flex-shrink: 0; padding: 0 !important; border-radius: 4px !important; box-shadow: none !important; border: 1px solid rgba(96, 141, 248, 0.15) !important; overflow: hidden; }   // flex-shrink: 0：页面根盒子是纵向 flex 且自己负责滚动，不加这个，带 overflow 的面板会被压成容器高度、内容被裁掉、没法往下滚

// ── 页头 ──
.qh { position: relative; padding: 14px 20px 12px; background: linear-gradient(180deg, color-mix(in srgb, var(--indigo) 6%, transparent), transparent); }
.qh__top { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.qh__title { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; color: var(--text-1); }
.qh__ic { flex-shrink: 0; margin-right: -4px; color: var(--indigo); }
.qh__id { font-size: 12px; letter-spacing: 0.05em; color: var(--text-3); }
.qh__right { display: flex; align-items: center; gap: 14px; margin-left: auto; }
.qh__hint { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-3); }
@keyframes qspin { to { transform: rotate(360deg); } }
// 状态：浅色底的胶囊 + 状态图标（已发布是一枚带对勾的徽章），文字同色
.qstatus { display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 14px 0 9px; border-radius: 14px; font-size: 13px; font-weight: 600; letter-spacing: 0.03em; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 14%, transparent); box-shadow: inset 0 0 0 1px color-mix(in srgb, currentColor 22%, transparent); }
.qstatus.is-published { color: var(--green); background: linear-gradient(135deg, color-mix(in srgb, var(--green) 20%, transparent), color-mix(in srgb, var(--green) 8%, transparent)); }
.qstatus.is-pending_review { color: var(--amber); background: linear-gradient(135deg, color-mix(in srgb, var(--amber) 20%, transparent), color-mix(in srgb, var(--amber) 8%, transparent)); }
.qstatus.is-analyzing { color: var(--indigo); background: linear-gradient(135deg, color-mix(in srgb, var(--indigo) 20%, transparent), color-mix(in srgb, var(--indigo) 8%, transparent)); }
.qstatus.is-analyzing svg { animation: qspin 1.2s linear infinite; }
.qh__hint svg { color: var(--indigo); }
@keyframes qpulse { 0%, 100% { box-shadow: 0 0 0 0 color-mix(in srgb, currentColor 55%, transparent); } 60% { box-shadow: 0 0 0 5px transparent; } }
.qh__meta { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 12px; margin-top: 10px; }
.qm { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text-2); }
.qm--type { font-weight: 600; color: var(--indigo); }
.qm--path em { margin: 0 7px; font-style: normal; color: var(--text-3); }
.qm--kp { color: var(--teal); }
.qm--kp b { margin-right: 1px; font-weight: 400; opacity: 0.6; }
.qm--diff { font-weight: 600; }
.qm--diff.is-basic { color: var(--green); }
.qm--diff.is-advanced { color: var(--amber); }
.qm--diff.is-challenge { color: var(--red); }
.qm__dot { width: 3px; height: 3px; border-radius: 50%; background: var(--text-3); opacity: 0.6; }
.qmeter { display: inline-flex; align-items: flex-end; gap: 2px; }
.qmeter i { width: 3px; border-radius: 1px; background: currentColor; opacity: 0.25; }
.qmeter i:nth-child(1) { height: 7px; } .qmeter i:nth-child(2) { height: 11px; } .qmeter i:nth-child(3) { height: 15px; }
.qm--diff.is-basic .qmeter i:nth-child(1), .qm--diff.is-advanced .qmeter i:nth-child(-n+2), .qm--diff.is-challenge .qmeter i { opacity: 1; }

// ── 网格：模块之间只用细线分隔 ──
.qform { border-top: 1px solid var(--border); }
.qgrid { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); }
.qcard--stem { grid-column: span 8; --qc: var(--indigo); }
.qcard--path { grid-column: span 4; --qc: var(--teal); border-left: 1px solid var(--border); }
.qcard--answer { grid-column: span 7; --qc: var(--green); }
.qcard--solution { grid-column: span 5; --qc: var(--amber); border-left: 1px solid var(--border); }
.qcard--power { grid-column: span 12; --qc: var(--purple); }
.qerr { grid-column: span 12; }
.qcard--stem.is-wide { grid-column: span 12; }
.qcard--answer, .qcard--solution, .qcard--power { border-top: 1px solid var(--border); }
@media (min-width: 1181px) {
  .qgrid--sm .qcard--answer { grid-column: span 5; }
  .qgrid--sm .qcard--solution { grid-column: span 7; }
  .qgrid--sm .qcard--answer .qcard__sub, .qgrid--sm .qcard--answer .qcard__hint { display: none; }   // 窄卡片里标题要一行放下，题型提示在页头已经有了
  .qgrid--md .qcard--answer { grid-column: span 6; }
  .qgrid--md .qcard--solution { grid-column: span 6; }
}
@media (max-width: 1180px) { .qcard--stem, .qcard--path, .qcard--answer, .qcard--solution { grid-column: span 12; border-left: 0; } .qcard--path { border-top: 1px solid var(--border); } }

// ── 模块：没有盒子，只有标题 + 内容 ──
.qcard { display: flex; flex-direction: column; min-width: 0; padding: 14px 20px 16px; }
.qcard__hd { display: flex; align-items: center; gap: 4px; margin-bottom: 10px; }
.qic { flex-shrink: 0; color: var(--qc); }
.qcard__t { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.qcard__t h4 { white-space: nowrap; margin: 0; font-size: 13.5px; font-weight: 700; letter-spacing: 0.02em; color: var(--text-1); }
.qcard__sub { font-size: 11.5px; color: var(--text-3); }
.qcard__hint { margin-left: auto; font-size: 11.5px; color: var(--text-3); }
.qcard__bd { flex: 1; display: flex; flex-direction: column; }
.qcard__bd > .el-textarea { flex: 1; }

// 题目内容（只读）：引号装饰 + 大字题干 + 两列选项（正确项高亮）
.qstem { position: relative; padding: 2px 0 0 38px; }
.qstem__q { position: absolute; left: 0; top: 0; color: var(--qc); opacity: 0.35; }
.qstem__t { margin: 0; font-size: 16.5px; line-height: 1.9; font-weight: 500; letter-spacing: 0.01em; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.qstem__opts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 28px; margin: 14px 0 0; padding: 0; list-style: none; }
.qstem__opts li { display: flex; align-items: baseline; gap: 10px; padding: 7px 0; border-bottom: 1px dashed color-mix(in srgb, var(--text-3) 24%, transparent); font-size: 14.5px; line-height: 1.6; color: var(--text-2); }
.qstem__opts li i { flex-shrink: 0; display: grid; place-items: center; width: 22px; height: 22px; align-self: center; border-radius: 50%; font-style: normal; font-size: 12px; font-weight: 700; color: var(--text-3); background: color-mix(in srgb, var(--text-3) 14%, transparent); }
.qstem__opts li span { flex: 1; min-width: 0; }
.qstem__opts li.on { color: var(--text-1); font-weight: 600; border-bottom-color: color-mix(in srgb, var(--green) 45%, transparent); }
.qstem__opts li.on i { color: #fff; background: var(--green); }
.qstem__opts li.on svg { align-self: center; color: var(--green); }
.q-stem-view { padding-left: 16px; border-left: 3px solid color-mix(in srgb, var(--qc) 60%, transparent); font-size: 16px; line-height: 2; color: var(--text-1); white-space: pre-wrap; word-break: break-word; }
.q-stem-input :deep(.el-textarea__inner) { font-size: 15.5px; line-height: 1.85; padding: 14px 16px; }
.qattr { display: flex; flex-wrap: wrap; gap: 10px 26px; margin-top: 12px; }
.qattr__g { display: flex; align-items: center; gap: 12px; }
.qattr__l { font-size: 13px; color: var(--text-3); white-space: nowrap; }

// 归属路径
.qpath { margin: 0; padding: 0; list-style: none; }
.qpath__it { position: relative; display: flex; flex-direction: column; gap: 4px; padding: 0 0 12px 20px; min-width: 0; }
.qpath__it:last-child { padding-bottom: 0; }
.qpath__it::before { content: ''; position: absolute; left: 0; top: 5px; width: 9px; height: 9px; border-radius: 50%; background: var(--qc); }
.qpath__it::after { content: ''; position: absolute; left: 4px; top: 18px; bottom: -4px; width: 1px; background: color-mix(in srgb, var(--qc) 35%, transparent); }
.qpath__it:last-child::after { display: none; }
.qpath__k { font-size: 12.5px; color: var(--text-3); line-height: 16px; }
.qpath__v { font-size: 15px; font-weight: 500; line-height: 1.6; color: var(--text-1); word-break: break-word; }
.qpath :deep(.el-select) { width: 100%; }
.qpath--edit { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 10px; }
.qpath--edit .qpath__it { padding: 0; gap: 6px; }
.qpath--edit .qpath__it::before, .qpath--edit .qpath__it::after { display: none; }
.qpath--edit .qpath__it:nth-child(4), .qpath--edit .qpath__it:nth-child(5) { grid-column: 1 / -1; }

// 题目答案
.qcard--answer .answer-block { background: transparent !important; padding: 0 !important; border: 0 !important; margin: 0 !important; }
.qopts { display: flex; gap: 8px; flex-wrap: wrap; }
.qopt { display: inline-flex; align-items: center; justify-content: center; gap: 4px; min-width: 32px; height: 24px; padding: 0 10px; border-radius: 12px; font-size: 12.5px; font-weight: 600; color: var(--text-3); background: color-mix(in srgb, var(--text-3) 10%, transparent); }
.qopt.on { color: #fff; background: var(--green); }
.qblanks { margin: 0; padding: 0; list-style: none; display: grid; gap: 10px; }
.qblanks li { display: flex; align-items: baseline; gap: 12px; }
.qblanks i { font-style: normal; font-size: 12.5px; font-weight: 600; color: var(--green); }
.qblanks span { font-size: 14px; font-weight: 600; color: var(--text-1); }
.qtf { display: inline-flex; align-items: center; gap: 6px; font-size: 14px; font-weight: 700; }
.qtf.is-true { color: var(--green); }
.qtf.is-false { color: var(--red); }
.qfinal { display: flex; align-items: flex-start; gap: 8px; font-size: 15px; font-weight: 700; line-height: 1.7; color: var(--text-1); }
.qfinal svg { flex-shrink: 0; margin-top: 5px; color: var(--green); }
.qsteps { margin: 0; padding: 0; list-style: none; }
.qsteps li { position: relative; display: flex; gap: 12px; padding-bottom: 14px; }
.qsteps li:last-child { padding-bottom: 0; }
.qsteps li:not(:last-child)::before { content: ''; position: absolute; left: 11.5px; top: 27px; bottom: 2px; width: 1px; background: color-mix(in srgb, var(--green) 35%, transparent); }
.qsteps i { position: relative; z-index: 1; flex-shrink: 0; display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; font-style: normal; font-size: 12px; font-weight: 700; color: #fff; background: var(--green); }
.qsteps span { padding-top: 1px; font-size: 15px; line-height: 1.8; color: var(--text-1); }

// 参考解析
.q-solution-view { padding-left: 16px; border-left: 3px solid color-mix(in srgb, var(--qc) 60%, transparent); font-size: 15px; line-height: 2; color: var(--text-1); white-space: pre-wrap; }

// 五力训练
.qsum { margin-left: 10px; font-size: 12.5px; font-weight: 600; }
.qsum.is-ok { color: var(--green); }
.qsum.is-bad { color: var(--red); }
.qpower { display: grid; grid-template-columns: 460px minmax(0, 1fr); gap: 4px 28px; align-items: center; }
.qpower__radar { width: 100%; height: 350px; }
.qpower__list { margin: 0; padding: 0; list-style: none; display: grid; gap: 14px; }
.qpower__row { display: grid; grid-template-columns: 82px minmax(60px, 1fr) 78px; align-items: center; gap: 6px 16px; }
.qpower__name { display: inline-flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 600; color: var(--text-1); }
.qpower__name i { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.qpower__bar { display: grid; grid-template-columns: repeat(10, 1fr); gap: 3px; height: 8px; }
.qpower__bar i { border-radius: 2px; background: color-mix(in srgb, var(--text-3) 20%, transparent); transition: background 0.2s ease; }
.qpower__bar i.on { background: var(--pc); }
.qpower__num { font-size: 16px; font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; color: var(--text-1); }
.qpower__in { width: 78px !important; }
.qpower__why, .qpower__why-in { grid-column: 1 / -1; margin: 0; }
.qpower__why { font-size: 13.5px; line-height: 1.7; color: var(--text-2); }
@media (max-width: 1100px) { .qpower { grid-template-columns: 1fr; } }
@media (max-width: 1400px) { .qpower { grid-template-columns: 400px minmax(0, 1fr); } }

// 典型错误：一行带图标的提醒，不再是一个盒子
.qerr { display: flex; gap: 10px; padding: 12px 20px 14px; border-top: 1px solid var(--border); }
.qic--warn { margin-top: 2px; color: var(--amber); }
.qerr__main { flex: 1; min-width: 0; }
.qerr__main h4 { margin: 0 0 4px; font-size: 13.5px; font-weight: 700; color: var(--text-1); }
.qerr__main h4 small { margin-left: 8px; font-size: 11.5px; font-weight: 400; color: var(--text-3); }
.qerr__txt { margin: 0; font-size: 15px; line-height: 1.85; color: var(--text-1); }

// 表单：标签在上；输入框改成淡底、无边框，悬停 / 聚焦才出现描边
.qform :deep(.el-form-item) { margin-bottom: 10px; }
.qform :deep(.el-form-item:last-child) { margin-bottom: 0; }
.qform :deep(.el-form-item__label) { height: auto !important; margin-bottom: 6px !important; padding: 0 !important; font-size: 12px; font-weight: 500; line-height: 18px !important; color: var(--text-3); }
.qform :deep(.el-input__wrapper), .qform :deep(.el-select__wrapper), .qform :deep(.el-textarea__inner) { background: color-mix(in srgb, var(--text-3) 9%, transparent) !important; border: 1px solid transparent !important; }
.qform :deep(.el-input__wrapper:hover), .qform :deep(.el-select__wrapper:hover), .qform :deep(.el-textarea__inner:hover) { border-color: color-mix(in srgb, var(--indigo) 35%, transparent) !important; }
.qform :deep(.el-input__wrapper.is-focus), .qform :deep(.el-select__wrapper.is-focused), .qform :deep(.el-textarea__inner:focus) { border-color: var(--indigo) !important; background: color-mix(in srgb, var(--indigo) 6%, transparent) !important; }
// 分段按钮 / 单选：圆角胶囊，无描边
.qform :deep(.el-radio-group) { display: flex; flex-wrap: wrap; gap: 8px; }
.qform :deep(.el-radio-button__inner) { padding: 7px 16px; border: 0 !important; border-radius: 16px !important; font-size: 13px; color: var(--text-2); background: color-mix(in srgb, var(--text-3) 10%, transparent); box-shadow: none !important; }
.qform :deep(.el-radio-button) { --el-radio-button-checked-bg-color: var(--indigo); }
.qform :deep(.el-radio-button.is-active .el-radio-button__inner) { color: #fff; background: var(--indigo); }
.qform :deep(.qcard--answer .el-radio), .qform :deep(.qcard--answer .el-checkbox) { margin-right: 0; height: 26px; padding: 0 10px; border: 0; border-radius: 13px; background: color-mix(in srgb, var(--text-3) 10%, transparent); }
.qform :deep(.qcard--answer .el-radio.is-checked), .qform :deep(.qcard--answer .el-checkbox.is-checked) { background: color-mix(in srgb, var(--green) 16%, transparent); }
.qform :deep(.qcard--answer .el-checkbox-group) { display: flex; flex-wrap: wrap; gap: 8px; }
</style>

<style>
/* （已去掉对所有子模块的统一云晕：「题目内容」等子模块沿用全局玻璃面板的背景，与摘要页「学习信息摘要」一致；下面只保留「题目详情」子模块的云晕）
   详情页子模块的云晕：全局玻璃面板的云晕是固定像素大小（约 360~420px）的两团光，一个子模块很高（如「题目详情」）时
   只有左上和右下两个角有光，中间一大片是平的。云晕用固定大小的椭圆（480px × 260px）：宽而矮的子模块（如「题目内容」）不会被拉成一条很长的光带，
   高的子模块也只在角上有光。注意不能在渐变尺寸里用 min() / max()：浏览器会判整条 background 无效，云晕整个不显示。
   不加 scoped：选择器要从 html / .content-area 开头，才压得过 style.scss 里的全局规则。 */

/* 详情态子模块：边框高亮固定在左上角（覆盖 edgeHighlight 写入的随机位置） */
.content-area .page-root.is-detail .section-block {
  --hl-x: 0% !important;
  --hl-y: 0% !important;
}

/* 「题目详情」子模块（详情态）：左上角云晕（右下角保留一团）；暗色下恢复定时反光（二级页面默认去掉了反光，这里单独打开） */
html[data-theme="dark"] .content-area .page-root.is-detail .section-block.detail-block {
  background:
    radial-gradient(ellipse 480px 260px at 0% 0%, rgba(214, 220, 255, 0.14), transparent 72%),
    radial-gradient(ellipse 480px 260px at 104% 106%, rgba(150, 160, 240, 0.11), transparent 72%),
    linear-gradient(160deg, rgba(26, 30, 56, 0.62), rgba(12, 14, 28, 0.74)) !important;
}
html[data-theme="light"] .content-area .page-root.is-detail .section-block.detail-block {
  background:
    radial-gradient(ellipse 480px 260px at 0% 0%, rgba(94, 141, 249, 0.17), transparent 72%),
    radial-gradient(ellipse 480px 260px at 104% 106%, rgba(94, 141, 249, 0.08), transparent 72%),
    rgba(255, 255, 255, 0.74) !important;
}
@media (prefers-reduced-motion: no-preference) {
  html[data-theme="dark"] .content-area.no-shine .page-root.is-detail .section-block.detail-block::after {
    animation: panel-shine 9s ease-in-out infinite;
    opacity: 1;
  }
}
</style>
