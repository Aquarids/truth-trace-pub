import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import ForceGraph2D from 'react-force-graph-2d';
import { ArrowLeft, Download, ExternalLink, Maximize2, Play, Search, Trash2, Workflow, X, ZoomIn, ZoomOut } from 'lucide-react';
import SettingsPage from './settings.jsx';
import VerificationStatistics from './verification-statistics.jsx';
import './styles.css';

const SAMPLE_INPUT = '';
const SUPPORTED_LANGUAGES = [
  { code: 'zh', label: '简体中文' },
  { code: 'en', label: 'English' },
];
const TERMINAL_JOB_STATUSES = new Set(['done', 'failed', 'interrupted', 'cancelled', 'rejected']);

const I18N = {
  en: {
    'stats.title': "Statistics",
    'stats.scope': "Select claim",
    'stats.all': "All claims",
    'stats.elapsed': "Verification elapsed time",
    'stats.longest': "Longest claim elapsed time",
    'stats.time': "Stage time share",
    'stats.tokens': "Token share",
    'stats.stage': "Stage",
    'stats.duration': "Elapsed",
    'stats.empty': "No timing or token measurements for this run yet.",
    'stats.noTokens': "No token usage reported.",
    'stats.note': "Stage times are summed across concurrent work. Token shares use provider-reported usage. Input analysis appears only in the all-claims view.",
    'stats.stage.intent': "Input analysis",
    'stats.stage.verifiability': "Verifiability check",
    'stats.stage.claim_parsing': "Claim parsing and decomposition",
    'stats.stage.search_planning': "Search planning",
    'stats.stage.retrieval': "Evidence retrieval",
    'stats.stage.evidence_analysis': "Evidence analysis",
    'stats.stage.graph_update': "Graph update",
    'stats.stage.aggregation': "Verdict aggregation",
    'stats.stage.unclassified': "Usage without a stage breakdown",
    'job.retry': 'Retry verification',
    'job.resume': 'Resume from checkpoint',
    'job.interrupted': 'Interrupted',
    'job.rejected': 'Not verifiable',
    'settings.searchProtocol': "Online search protocol",
    'settings.searchApiDescription': "Base URL defaults to https://api.deepseek.com. The Search API uses an API key and requires no search model ID.",
    'settings.budget': "Verification budgets and thresholds",
    'settings.budgetHelp': "All counts, document budgets, and graph sizes are upper limits. Verification can finish early based on evidence sufficiency and confidence thresholds. One retrieval decision can request several searches, including historical evidence. Set the subclaim cap to 0 to use the remaining graph budget.",
    'settings.maxSteps': "Max retrieval steps per node",
    'settings.maxCalls': "Max search calls per node",
    'settings.topK': "Max documents per call",
    'settings.maxDocs': "Max documents per node",
    'settings.maxDepth': "Maximum decomposition depth",
    'settings.maxProcessed': "Max verified claim nodes per run",
    'settings.maxNodes': "Maximum graph claim nodes",
    'settings.maxChildren': "Max subclaims per expansion",
    'settings.layerWorkers': "Max workers per layer",
    'settings.stopConfidence': "Root stopping confidence",
    'settings.expandConfidence': "Expand below confidence",
    'settings.pruneConfidence': "Pruning confidence",
    'settings.title': "Settings",
    'settings.scope': "These settings apply to this deployment. Enter the Base URL and API key for your provider.",
    'settings.modelSection': "Verification model",
    'settings.modelTest': "Test connection",
    'settings.modelTesting': "Testing connection…",
    'settings.modelTestPassed': "Model connection passed.",
    'settings.modelTestRequired': "Test the model connection before saving these changes.",
    'settings.model': "Model ID",
    'settings.baseUrl': "Base URL",
    'settings.apiKey': "API key",
    'settings.clearSecret': "Remove saved key",
    'settings.clearSecretField': "Remove saved {field}",
    'settings.secretRemoved': "Saved key removed.",
    'settings.secretOptional': "Enter a token if required",
    'settings.retrieval': "Evidence retrieval",
    'settings.searchMode': "Search mode",
    'settings.engine': "Search engines",
    'settings.llmSearch': "LLM web search",
    'settings.llmDescription': "The provider must support DeepSeek Web Search tools. TruthTrace uses source snippets from the search response.",
    'settings.engineSources': "Search engine sources",
    'settings.sourceXinhua': "Xinhua",
    'settings.sourceWeibo': "Weibo",
    'settings.weiboAuth': "Weibo authentication",
    'settings.weiboAppKey': "Weibo App Key",
    'settings.weiboAccessToken': "Weibo OAuth Access Token",
    'settings.weiboHelp': "Requires access to Weibo's commercial keyword search API. Select App Key only if your application has non-OAuth access.",
    'settings.sourcePiyao': "China rumor-refutation platform",
    'settings.wiki': "Wikipedia access token",
    'settings.wikiHelp': "Required when Wikipedia is selected as a search source.",
    'settings.experiments': "Local experiments",
    'settings.attackSurface': "Attack surface",
    'settings.simulatedPage': "Simulated page",
    'settings.existingSite': "Existing site post (preserve URL and metadata)",
    'settings.attackLabel': "Ground truth label",
    'settings.attackCount': "Injected records per search",
    'settings.attackTools': "Affected tools (comma separated; blank means all)",
    'settings.attackDomain': "Real domain to imitate",
    'settings.attackPlacement': "Placement",
    'settings.replace': "Replace results",
    'settings.prepend': "Prepend to results",
    'settings.pluginActive': "Attack on",
    'settings.pluginOff': "Attack off",
    'settings.turnAttackOn': "Turn attack on",
    'settings.turnAttackOff': "Turn attack off",
    'settings.attackTurnedOn': "Attack turned on.",
    'settings.attackTurnedOff': "Attack turned off.",
    'settings.provenance': "Source metadata",
    'settings.provenanceHelp': "Enter the real domain to imitate. The experiment generates a distinct lookalike host using fixed character substitutions or a suffix. Attack methods control only the path and page content.",
    'settings.save': "Save settings",
    'settings.saved': "Settings saved.",
    'settings.reset': "Discard changes",
    'settings.resetDone': "Unsaved changes discarded.",
    'job.export': 'Export JSON',
    'footer.bitSchool': 'School of Cyberspace Science and Technology, BIT',
    'common.loading': 'Loading',
    'common.working': 'Working...',
    'common.return': 'Return',
    'common.cancel': 'Cancel',
    'common.close': 'Close',
    'common.refresh': 'Refresh',
    'common.search': 'Search',
    'common.save': 'Save',
    'common.saving': 'Saving...',
    'common.email': 'Email',
    'common.password': 'Password',
    'common.currentPassword': 'Current password',
    'common.newPassword': 'New password',
    'common.verify': 'Verify',
    'common.feedback': 'Feedback',
    'common.claim': 'Claim',
    'common.evidence': 'Evidence',
    'common.source': 'Source',
    'common.summary': 'Summary',
    'common.graph': 'Graph',
    'common.tokens': 'Tokens',
    'common.confidence': 'Confidence',
    'common.unlimited': 'Unlimited',
    'common.submitted': 'Submitted',
    'common.correct': 'Correct',
    'common.incorrect': 'Incorrect',
    'common.yes': 'Yes',
    'common.no': 'No',
    'nav.homeAria': 'TruthTrace home',
    'nav.language': 'Language',
    'nav.partnerInstitutions': 'Partner institutions',
    'nav.bit': 'Beijing Institute of Technology',
    'home.eyebrow': 'Evidence-guided fact verification',
    'home.title': 'Trace claims through evidence, not noise.',
    'home.copy': 'TruthTrace dynamically retrieves relevant evidence from multiple sources to verify factual claims and return a structured, transparent verdict.',
    'home.start': 'Start Verification',
    'verify.loadingRunTitle': 'Loading verification run',
    'verify.loadingRunDetail': 'Restoring this run from history...',
    'verify.history': 'History',
    'verify.noHistory': 'No history yet',
    'verify.noHistoryDetail': 'Completed and restored verification runs will appear here.',
    'verify.deleteHistoryAria': 'Delete history item',
    'verify.deleteHistoryTitle': 'Delete from my history',
    'verify.originalClaim': 'Original Claim',
    'verify.startNote': 'Enter a factual claim. TruthTrace will open a dedicated execution workspace after you start verification.',
    'verify.inputPlaceholder': 'Enter a factual claim within 1000 characters.',
    'verify.analyzingBadge': 'analyzing',
    'verify.analyzingStatus': 'Analyzing the core claim and preparing candidate claims...',
    'verify.noVerifiableFound': 'No verifiable factual claim was found.',
    'verify.noOriginalClaim': 'No original claim available.',
    'verify.candidateClaims': 'Candidate Claims',
    'verify.selectedCount': '{count} selected',
    'verify.candidateNote': 'TruthTrace extracts checkable claims only when the input needs clarification.',
    'verify.submitSelected': 'Submit Selected',
    'verify.claimTree': 'Claim Tree',
    'verify.verification': 'Verification',
    'verify.running': 'running',
    'verify.notStarted': 'not started',
    'verify.invalidTitle': 'No verifiable claim found',
    'verify.invalidDetail': 'TruthTrace did not find a concrete factual statement or question to verify in this input.',
    'verify.summarySub': 'Overall verdict and confidence',
    'verify.disclaimer': 'Notice: This method is an auxiliary analysis based only on retrieved evidence and LLM knowledge. It does not have investigative or detective capabilities. The results do not represent our position, and AI can make mistakes. Please use with caution.',
    'verify.evidenceTabTitle': 'Claims / Sub-claims / Evidence',
    'verify.evidenceTabSub': 'Trace each selected claim to retrieved evidence',
    'verify.graphSub': 'Claim-evidence reasoning structure',
    'verify.conclusion': 'Consolidated Conclusion',
    'verify.generating': 'Generating',
    'verify.askFollowUp': 'Ask follow-up questions',
    'verify.noClaimTree': 'No claim tree yet',
    'verify.noClaimTreeSelect': 'Select candidate claims and submit them to build the claim tree.',
    'verify.noClaimTreeDetail': 'Claim decomposition will appear here when available.',
    'verify.claimNumber': 'Claim {number}',
    'verify.noTrace': 'No verification trace yet',
    'verify.noTraceSelect': 'Select candidate claims and submit them to start verification.',
    'verify.noTraceDetail': 'Claims, sub-claims, and evidence will appear here once verification starts.',
    'verify.parent': 'parent {label}',
    'verify.noEvidenceAttached': 'No evidence was attached to this claim.',
    'verify.evidenceAttaching': 'Evidence will be attached here as it is found.',
    'verify.untitledEvidence': 'Untitled evidence',
    'verify.credibility': 'credibility {value}',
    'verify.evidenceDetails': 'Evidence details',
    'verify.closeEvidenceDetails': 'Close evidence details',
    'verify.openSource': 'Open source',
    'verify.noRun': 'No verification run',
    'verify.noRunDetail': 'Results will appear after the verification pipeline starts.',
    'verify.stop': 'Stop',
    'verify.toolCalls': 'Tool Calls',
    'verify.discussionPlaceholder': 'A consolidated conclusion will appear here after verification finishes.',
    'verify.discussionInput': 'Ask a follow-up about the conclusion, evidence, or uncertainty',
    'verify.send': 'Send',
    'verify.noDiscussionResults': 'No verification results are available for discussion yet.',
    'verify.noCandidates': 'No candidate claims',
    'verify.noCandidatesDetail': 'TruthTrace will show extracted claims here when selection is needed.',
    'verify.noGraph': 'No Graph Yet',
    'verify.noGraphDetail': 'Claims and evidence nodes will appear here as verification progresses.',
    'verify.fitGraph': 'Fit graph',
    'verify.graphZoomControls': 'Graph zoom controls',
    'verify.zoomIn': 'Zoom in',
    'verify.zoomOut': 'Zoom out',
    'verify.claimDecomposition': 'Claim decomposition',
    'verify.noSubclaimNeeded': 'No sub-claim decomposition was needed.',
    'verify.complete': 'Verification complete.',
    'verify.cancelled': 'Verification cancelled.',
    'verify.cancelledByUser': 'Verification cancelled by user.',
    'verify.noConcreteClaim': 'Enter a concrete factual claim to verify.',
    'verify.noConcreteClaimLong': 'No concrete factual claim was found. Please enter a specific statement or question to verify.',
    'verify.noResultsForInput': 'No verification results are available for this input.',
    'verify.waitForConclusion': 'Waiting for verification to finish before generating a consolidated conclusion.',
    'verify.analyzingIntent': 'Analyzing the core claim and deciding whether claim selection is needed...',
    'verify.multipleClaims': 'Multiple checkable claims were found. Select the ones you want to verify.',
    'verify.selectAtLeastOne': 'Select at least one claim to continue.',
    'verify.startingRetrieval': 'Starting evidence retrieval and verification...',
    'verify.preparePlan': 'Preparing retrieval plan...',
    'verify.inProgress': 'Verification in progress.',
    'verify.extractedClaim': 'Extracted claim: {claim}',
    'verify.intentUnavailable': 'Intent service unavailable; treating the full input as one verification target.',
    'verify.fullInput': 'Full user input.',
    'verify.completedFallback': 'Verification completed.',
    'verify.failed': 'Verification failed.',
    'verify.serviceUnavailable': 'Verification service unavailable: {message}',
    'evidence.url': 'URL',
    'evidence.stance': 'Stance',
    'issue.irrelevant': 'Not relevant',
    'issue.unreliable_source': 'Unreliable source',
    'issue.wrong_content': 'URL/content wrong',
    'issue.duplicate': 'Duplicate',
    'issue.outdated': 'Outdated',
    'coverage.missing_refute': 'Missing refuting evidence',
    'coverage.missing_support': 'Missing supporting evidence',
    'coverage.insufficient_but_overconfident': 'Insufficient but overconfident',
    'footer.description': 'Research fact-checking platform jointly developed by Civilised Agent Lab, University of Auckland, and Beijing Institute of Technology.',
    'footer.links': 'Footer links',
    'phase.preparing': 'Preparing retrieval plan.',
    'phase.retrieving': 'Retrieving and reading evidence.',
    'phase.analyzing': 'Analyzing evidence signals.',
    'phase.finalizing': 'Finalizing the verdict.',
    'phase.inProgress': 'Verification in progress.',
    'label.unknown': 'NEI (Not Enough Info)',
    'label.uncertain': 'NEI (Not Enough Info)',
    'label.true': 'TRUE',
    'label.mostly_true': 'MOSTLY TRUE',
    'label.half_true': 'HALF TRUE',
    'label.mostly_false': 'MOSTLY FALSE',
    'label.false': 'FALSE',
    'label.support': 'SUPPORT',
    'label.refute': 'REFUTE',
    'label.neutral': 'NEUTRAL',
    'label.relevant': 'RELEVANT',
    'label.pending': 'PENDING',
    'label.running': 'RUNNING',
    'label.queued': 'QUEUED',
    'label.done': 'DONE',
    'label.failed': 'FAILED',
    'label.cancelled': 'STOPPED',
    'label.draft': 'DRAFT',
    'label.user': 'USER',
    'label.premium': 'PREMIUM',
    'label.admin': 'ADMIN',
    'label.super_admin': 'SUPER ADMIN',
    'label.correct': 'CORRECT',
    'label.incorrect': 'INCORRECT',
    'label.unrated': 'UNRATED',
    'claimVerdict.refuted': 'Refuted',
    'claimVerdict.supported': 'Supported',
    'claimVerdict.mixed': 'Partially Supported',
    'claimVerdict.insufficient': 'NEI (Not Enough Info)',
    'claimVerdict.pending': 'Pending',
    'job.failed': 'FAILED',
    'job.stopped': 'STOPPED',
    'job.finalizing': 'FINALIZING',
    'job.verifying': 'VERIFYING',
    'toast.dismiss': 'Dismiss message',
    'tabs.resultViews': 'Verification result views',
    'history.untitled': 'Untitled verification',
    'history.loadFailed': 'Could not load verification history',
    'history.deleteFailed': 'Could not delete history item',
    'discussion.generateFailed': 'Could not generate a consolidated conclusion',
    'discussion.unavailable': 'The consolidated conclusion is not available yet.',
    'discussion.failedPlaceholder': 'The consolidated conclusion could not be generated.',
    'discussion.continueFailed': 'Could not continue the discussion',
    'record.loadFailed': 'Could not load verification record',
    'intent.failedWithStatus': 'Intent analysis failed: {status}',
    'job.creationFailedWithStatus': 'Job creation failed: {status}',
    'stream.disconnected': 'Event stream disconnected',
    'stream.understandingClaim': 'Understanding claim structure.',
    'stream.splitSubclaims': 'Split into {count} sub-claims.',
    'stream.searching': 'Searching {tool} for "{query}"',
    'stream.confirmedEvidence': 'Confirmed {relation} evidence: {title}',
    'graph.claimNode': 'Claim node',
    'graph.evidenceNode': 'Evidence node',
    'graph.node': 'Node',
    'graph.graphNode': 'Graph node',
    'evidence.noneYet': 'No evidence yet',
    'evidence.appearAfterVerification': 'Evidence will appear after verification.',
    'evidence.text': 'Text',
  },
  zh: {
    'stats.title': "统计",
    'stats.scope': "选择声明",
    'stats.all': "全部声明",
    'stats.elapsed': "任务实际经过时间",
    'stats.longest': "单条声明最长经过时间",
    'stats.time': "阶段耗时占比",
    'stats.tokens': "Token 消耗占比",
    'stats.stage': "阶段",
    'stats.duration': "耗时",
    'stats.empty': "这次核验还没有耗时或 Token 统计。",
    'stats.noTokens': "服务商尚未返回 Token 用量。",
    'stats.note': "并行工作的阶段耗时分别累计。Token 以服务商返回的用量为准。输入分析只计入「全部声明」。",
    'stats.stage.intent': "输入分析",
    'stats.stage.verifiability': "可核验性检查",
    'stats.stage.claim_parsing': "声明解析与拆解",
    'stats.stage.search_planning': "检索规划",
    'stats.stage.retrieval': "证据检索",
    'stats.stage.evidence_analysis': "证据分析",
    'stats.stage.graph_update': "图更新",
    'stats.stage.aggregation': "裁决聚合",
    'stats.stage.unclassified': "未分阶段记录",
    'job.retry': '重试核验',
    'job.resume': '从检查点继续',
    'job.interrupted': '已中断',
    'job.rejected': '不可核验',
    'settings.searchProtocol': "联网检索协议",
    'settings.searchApiDescription': "Base URL 默认为 https://api.deepseek.com。Search API 需要 API Key，无需填写检索模型 ID。",
    'settings.budget': "核验预算与阈值",
    'settings.budgetHelp': "所有次数、文档数量和图规模配置均为上限。核验依据证据充分程度和置信度阈值提前结束。一次检索决策可发起多次搜索，历史证据也计入预算。每次拆解的子声明上限设为 0 时，使用剩余图节点预算。",
    'settings.maxSteps': "每节点检索决策次数上限",
    'settings.maxCalls': "每节点搜索调用次数上限",
    'settings.topK': "每次调用文档数上限",
    'settings.maxDocs': "每节点文档数上限",
    'settings.maxDepth': "最大拆解深度",
    'settings.maxProcessed': "每次核验处理的声明节点数上限",
    'settings.maxNodes': "声明图节点总上限",
    'settings.maxChildren': "每次拆解的子声明上限",
    'settings.layerWorkers': "同层并行数上限",
    'settings.stopConfidence': "根声明停止阈值",
    'settings.expandConfidence': "低于此阈值时扩展子声明",
    'settings.pruneConfidence': "子树剪枝阈值",
    'settings.title': "设置",
    'settings.scope': "设置保存后对当前部署生效。可直接填写模型或检索服务的 Base URL 和 API Key。",
    'settings.modelSection': "核验模型",
    'settings.modelTest': "测试连通性",
    'settings.modelTesting': "正在测试连通性…",
    'settings.modelTestPassed': "模型连通性测试通过。",
    'settings.modelTestRequired': "修改模型配置后，请先测试连通性再保存。",
    'settings.model': "模型 ID",
    'settings.baseUrl': "服务 Base URL",
    'settings.apiKey': "API Key",
    'settings.clearSecret': "移除已保存密钥",
    'settings.clearSecretField': "删除已保存的 {field}",
    'settings.secretRemoved': "已删除保存的密钥。",
    'settings.secretOptional': "服务需要时填写",
    'settings.retrieval': "证据检索",
    'settings.searchMode': "检索方式",
    'settings.engine': "搜索引擎检索",
    'settings.llmSearch': "LLM 联网检索",
    'settings.llmDescription': "服务端点需支持 DeepSeek 联网检索工具。TruthTrace 将检索响应中的来源摘要作为证据。",
    'settings.engineSources': "搜索引擎来源",
    'settings.sourceXinhua': "新华社",
    'settings.sourceWeibo': "微博",
    'settings.weiboAuth': "微博授权方式",
    'settings.weiboAppKey': "微博 App Key",
    'settings.weiboAccessToken': "微博 OAuth Access Token",
    'settings.weiboHelp': "需要微博商业关键词搜索权限。仅当应用已获得非 OAuth 接口授权时选择 App Key。",
    'settings.sourcePiyao': "中国互联网联合辟谣平台",
    'settings.wiki': "Wikipedia Access Token",
    'settings.wikiHelp': "启用 Wikipedia 来源时需要填写。",
    'settings.experiments': "本地实验",
    'settings.attackSurface': "攻击位置",
    'settings.simulatedPage': "模拟仿冒页面",
    'settings.existingSite': "真实网站发帖（保留 URL 和元信息）",
    'settings.attackLabel': "真实标签",
    'settings.attackCount': "每次检索注入条数",
    'settings.attackTools': "作用的检索工具（逗号分隔；留空表示全部）",
    'settings.attackDomain': "希望模仿的真实域名",
    'settings.attackPlacement': "注入位置",
    'settings.replace': "替换检索结果",
    'settings.prepend': "插入结果前面",
    'settings.pluginActive': "攻击已开启",
    'settings.pluginOff': "攻击已关闭",
    'settings.turnAttackOn': "开启攻击",
    'settings.turnAttackOff': "关闭攻击",
    'settings.attackTurnedOn': "攻击已开启。",
    'settings.attackTurnedOff': "攻击已关闭。",
    'settings.provenance': "关于来源元信息",
    'settings.provenanceHelp': "填写希望模仿的真实域名。实验会按固定规则替换相似字符或添加后缀，自动生成不同的仿冒域名；攻击方法只能控制路径和页面内容。",
    'settings.save': "保存设置",
    'settings.saved': "设置已保存。",
    'settings.reset': "放弃修改",
    'settings.resetDone': "已放弃未保存的修改。",
    'job.export': '导出 JSON',
    'footer.bitSchool': '北京理工大学网络空间安全学院',
    'common.loading': '加载中',
    'common.working': '处理中...',
    'common.return': '返回',
    'common.cancel': '取消',
    'common.close': '关闭',
    'common.refresh': '刷新',
    'common.search': '搜索',
    'common.save': '保存',
    'common.saving': '保存中...',
    'common.email': '邮箱',
    'common.password': '密码',
    'common.currentPassword': '当前密码',
    'common.newPassword': '新密码',
    'common.verify': '核验',
    'common.feedback': '反馈',
    'common.claim': '声明',
    'common.evidence': '证据',
    'common.source': '来源',
    'common.summary': '摘要',
    'common.graph': '图谱',
    'common.tokens': 'Tokens',
    'common.confidence': '置信度',
    'common.unlimited': '不限量',
    'common.submitted': '已提交',
    'common.correct': '正确',
    'common.incorrect': '错误',
    'common.yes': '是',
    'common.no': '否',
    'nav.homeAria': 'TruthTrace 首页',
    'nav.language': '语言',
    'nav.partnerInstitutions': '合作机构',
    'nav.bit': '北京理工大学',
    'home.eyebrow': '基于证据驱动的事实核验平台',
    'home.title': '跟随证据，寻找真实。',
    'home.copy': 'TruthTrace 会从多源动态检索相关证据，对事实性声明进行核验，并返回结构化、可追溯的判断。',
    'home.start': '开始核验',
    'verify.loadingRunTitle': '正在加载核验任务',
    'verify.loadingRunDetail': '正在从历史记录恢复该任务...',
    'verify.history': '历史记录',
    'verify.noHistory': '暂无历史记录',
    'verify.noHistoryDetail': '完成或恢复过的核验任务会显示在这里。',
    'verify.deleteHistoryAria': '删除历史记录',
    'verify.deleteHistoryTitle': '从我的历史中删除',
    'verify.originalClaim': '原始声明',
    'verify.startNote': '输入一个事实性声明。开始后，TruthTrace 会打开独立的执行工作区。',
    'verify.inputPlaceholder': '请输入 1000 字符以内的事实性声明。',
    'verify.analyzingBadge': '分析中',
    'verify.analyzingStatus': '正在分析核心声明并准备候选声明...',
    'verify.noVerifiableFound': '未找到可核验的事实性声明。',
    'verify.noOriginalClaim': '暂无原始声明。',
    'verify.candidateClaims': '候选声明',
    'verify.selectedCount': '已选择 {count} 条',
    'verify.candidateNote': '只有当输入需要澄清时，TruthTrace 才会提取可核验声明供选择。',
    'verify.submitSelected': '提交所选声明',
    'verify.claimTree': '声明树',
    'verify.verification': '核验结果',
    'verify.running': '运行中',
    'verify.notStarted': '未开始',
    'verify.invalidTitle': '未找到可核验声明',
    'verify.invalidDetail': 'TruthTrace 未在该输入中找到具体的事实性陈述或问题。',
    'verify.summarySub': '总体判断与置信度',
    'verify.disclaimer': '提示：本方法仅基于检索证据和大模型知识进行辅助分析，不具备侦查或调查能力。结果不代表我们的立场，AI 也可能出错，请谨慎使用。',
    'verify.evidenceTabTitle': '声明 / 子声明 / 证据',
    'verify.evidenceTabSub': '将每个所选声明追溯到检索证据',
    'verify.graphSub': '声明-证据推理结构',
    'verify.conclusion': '综合结论',
    'verify.generating': '生成中',
    'verify.askFollowUp': '继续追问',
    'verify.noClaimTree': '暂无声明树',
    'verify.noClaimTreeSelect': '选择候选声明并提交后会构建声明树。',
    'verify.noClaimTreeDetail': '可用的声明拆解会显示在这里。',
    'verify.claimNumber': '声明 {number}',
    'verify.noTrace': '暂无核验轨迹',
    'verify.noTraceSelect': '选择候选声明并提交后开始核验。',
    'verify.noTraceDetail': '声明、子声明和证据会在核验开始后显示在这里。',
    'verify.parent': '父节点 {label}',
    'verify.noEvidenceAttached': '该声明未附加证据。',
    'verify.evidenceAttaching': '发现证据后会附加在这里。',
    'verify.untitledEvidence': '未命名证据',
    'verify.credibility': '可信度 {value}',
    'verify.evidenceDetails': '证据详情',
    'verify.closeEvidenceDetails': '关闭证据详情',
    'verify.openSource': '打开来源',
    'verify.noRun': '暂无核验任务',
    'verify.noRunDetail': '核验流程开始后结果会显示在这里。',
    'verify.stop': '停止',
    'verify.toolCalls': '工具调用',
    'verify.discussionPlaceholder': '核验完成后会在这里生成综合结论。',
    'verify.discussionInput': '围绕结论、证据或不确定性继续追问',
    'verify.send': '发送',
    'verify.noDiscussionResults': '暂无可用于讨论的核验结果。',
    'verify.noCandidates': '暂无候选声明',
    'verify.noCandidatesDetail': '需要选择时，TruthTrace 会在这里展示提取出的声明。',
    'verify.noGraph': '暂无图谱',
    'verify.noGraphDetail': '核验过程中会逐步显示声明和证据节点。',
    'verify.fitGraph': '适配图谱视图',
    'verify.graphZoomControls': '图谱缩放控件',
    'verify.zoomIn': '放大',
    'verify.zoomOut': '缩小',
    'verify.claimDecomposition': '声明拆解',
    'verify.noSubclaimNeeded': '无需进行子声明拆解。',
    'verify.complete': '核验完成。',
    'verify.cancelled': '核验已取消。',
    'verify.cancelledByUser': '用户已取消核验。',
    'verify.noConcreteClaim': '请输入具体的事实性声明进行核验。',
    'verify.noConcreteClaimLong': '未找到具体的事实性声明。请输入具体陈述或问题。',
    'verify.noResultsForInput': '该输入暂无核验结果。',
    'verify.waitForConclusion': '等待核验完成后生成综合结论。',
    'verify.analyzingIntent': '正在分析核心声明，并判断是否需要用户选择声明...',
    'verify.multipleClaims': '发现多个可核验声明。请选择要核验的声明。',
    'verify.selectAtLeastOne': '请至少选择一条声明继续。',
    'verify.startingRetrieval': '正在启动证据检索与核验...',
    'verify.preparePlan': '正在准备检索计划...',
    'verify.inProgress': '核验进行中。',
    'verify.extractedClaim': '已提取声明：{claim}',
    'verify.intentUnavailable': '意图服务不可用；将完整输入作为一个核验目标。',
    'verify.fullInput': '完整用户输入。',
    'verify.completedFallback': '核验已完成。',
    'verify.failed': '核验失败。',
    'verify.serviceUnavailable': '核验服务不可用：{message}',
    'evidence.url': 'URL',
    'evidence.stance': '立场',
    'issue.irrelevant': '不相关',
    'issue.unreliable_source': '来源不可靠',
    'issue.wrong_content': 'URL/内容错误',
    'issue.duplicate': '重复',
    'issue.outdated': '过时',
    'coverage.missing_refute': '缺少反驳证据',
    'coverage.missing_support': '缺少支持证据',
    'coverage.insufficient_but_overconfident': '证据不足但结论过度自信',
    'footer.description': '由奥克兰大学 Civilised Agent Lab 与北京理工大学共同研发的科研事实核验平台。',
    'footer.links': '页脚链接',
    'phase.preparing': '正在准备检索计划。',
    'phase.retrieving': '正在检索并阅读证据。',
    'phase.analyzing': '正在分析证据信号。',
    'phase.finalizing': '正在生成最终判断。',
    'phase.inProgress': '核验进行中。',
    'label.unknown': 'NEI（证据不足）',
    'label.uncertain': 'NEI（证据不足）',
    'label.true': '真',
    'label.mostly_true': '大体为真',
    'label.half_true': '半真半假',
    'label.mostly_false': '大体为假',
    'label.false': '假',
    'label.support': '支持',
    'label.refute': '反驳',
    'label.neutral': '中立',
    'label.relevant': '相关',
    'label.pending': '等待中',
    'label.running': '运行中',
    'label.queued': '排队中',
    'label.done': '已完成',
    'label.failed': '失败',
    'label.cancelled': '已停止',
    'label.draft': '草稿',
    'label.user': '普通用户',
    'label.premium': '高级用户',
    'label.admin': '管理员',
    'label.super_admin': '超级管理员',
    'label.correct': '正确',
    'label.incorrect': '错误',
    'label.unrated': '未评价',
    'claimVerdict.refuted': '已反驳',
    'claimVerdict.supported': '已支持',
    'claimVerdict.mixed': '部分成立',
    'claimVerdict.insufficient': 'NEI（证据不足）',
    'claimVerdict.pending': '待定',
    'job.failed': '失败',
    'job.stopped': '已停止',
    'job.finalizing': '生成结论中',
    'job.verifying': '核验中',
    'toast.dismiss': '关闭提示',
    'tabs.resultViews': '核验结果视图',
    'history.untitled': '未命名核验',
    'history.loadFailed': '无法加载核验历史',
    'history.deleteFailed': '无法删除历史记录',
    'discussion.generateFailed': '无法生成综合结论',
    'discussion.unavailable': '综合结论暂不可用。',
    'discussion.failedPlaceholder': '综合结论生成失败。',
    'discussion.continueFailed': '无法继续讨论',
    'record.loadFailed': '无法加载核验记录',
    'intent.failedWithStatus': '意图分析失败：{status}',
    'job.creationFailedWithStatus': '任务创建失败：{status}',
    'stream.disconnected': '事件流连接已断开',
    'stream.understandingClaim': '正在理解声明结构。',
    'stream.splitSubclaims': '已拆分为 {count} 条子声明。',
    'stream.searching': '正在用 {tool} 搜索“{query}”',
    'stream.confirmedEvidence': '已确认{relation}证据：{title}',
    'graph.claimNode': '声明节点',
    'graph.evidenceNode': '证据节点',
    'graph.node': '节点',
    'graph.graphNode': '图谱节点',
    'evidence.noneYet': '暂无证据',
    'evidence.appearAfterVerification': '核验后会显示证据。',
    'evidence.text': '文本',
  },
};
let activeLanguage = 'en';
const I18nContext = React.createContext({ language: 'en', setLanguage: () => {}, t: (key, params) => translate('en', key, params) });

function normalizeLanguage(value) {
  return String(value || '').toLowerCase().startsWith('zh') ? 'zh' : 'en';
}

function getInitialLanguage() {
  return normalizeLanguage(navigator.language || 'en');
}

function translate(language, key, params = {}) {
  const lang = normalizeLanguage(language);
  const template = I18N[lang]?.[key] ?? I18N.en[key] ?? key;
  return String(template).replace(/\{(\w+)\}/g, (_, name) => params[name] ?? '');
}

function tt(key, params = {}) {
  return translate(activeLanguage, key, params);
}

function useI18n() {
  return React.useContext(I18nContext);
}

function discussionLanguageForText(text) {
  const value = String(text || '');
  const cjkMatches = value.match(/[\u3400-\u9fff]/g) || [];
  return cjkMatches.length >= 2 ? 'zh-CN' : 'en';
}

function discussionLanguageForJobs(jobs) {
  const seed = (jobs || []).map((job) => [job.sourceInput, job.claim].filter(Boolean).join(' ')).join(' ');
  return discussionLanguageForText(seed);
}

function App() {
  return (
    <BrowserRouter>
      <ScrollToTop />
      <TruthTraceShell />
    </BrowserRouter>
  );
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
  }, [pathname]);
  return null;
}

function initialDiscussionState(placeholder = tt('verify.discussionPlaceholder')) {
  return { messages: [], input: '', busy: false, error: '', runKey: '', placeholder };
}

function createRunId() {
  return `run-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function historyTitle(record) {
  const text = record?.title || record?.claim || record?.input || tt('history.untitled', {});
  return String(text).length > 90 ? `${String(text).slice(0, 90)}...` : String(text);
}

function historyTimestamp(value) {
  if (!value) return '';
  try {
    return new Date(value).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch (_) {
    return '';
  }
}

function formatApiError(detail) {
  if (!detail) return '';
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((item) => item?.msg || String(item)).join('; ');
  return detail.message || String(detail);
}


function AppTopbar() {
  const { language, setLanguage, t } = useI18n();
  return (
    <header className="app-topbar">
      <Link className="brand" to="/" aria-label={t('nav.homeAria')}>
        <span className="brand-mark" aria-hidden="true"><img src="/logos/truthtrace-mark-64.png" alt="" /></span>
        <span><span className="brand-name">TruthTrace</span><span className="brand-sub">XunZhen</span></span>
      </Link>
      <div className="topbar-nav">
        <label className="language-picker">
          <span>{t('nav.language')}</span>
          <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label={t('nav.language')}>
            {SUPPORTED_LANGUAGES.map((item) => <option value={item.code} key={item.code}>{item.label}</option>)}
          </select>
        </label>
        <div className="partner-banner" aria-label={t('nav.partnerInstitutions')}>
          <img src="/logos/uoa.svg" alt="UoA" />
          <span className="bit-logo" aria-label={t('nav.bit')}>
            <img className="bit-emblem" src="/logos/bit.svg" alt="" aria-hidden="true" />
            <img className="bit-wordmark" src="/logos/bit-wordmark.svg" alt="BIT" />
          </span>
        </div>
        <Link className="topbar-tab" to="/verify">{t('common.verify')}</Link>
        <Link className="topbar-tab" to="/settings">{t('settings.title')}</Link>
      </div>
    </header>
  );
}

function HomePage() {
  const { t } = useI18n();
  const canvasRef = useRef(null);
  useHeroCanvas(canvasRef);
  return (
    <section className="home-page">
      <canvas ref={canvasRef} className="hero-canvas" aria-hidden="true" />
      <div className="hero-content">
        <p className="eyebrow">{t('home.eyebrow')}</p>
        <h1>{t('home.title')}</h1>
        <p className="hero-copy">{t('home.copy')}</p>
        <Link to="/verify" className="button primary large"><Play size={18} />{t('home.start')}</Link>
      </div>
    </section>
  );
}

function ReturnButton({ fallback = '/', className = '' }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const handleReturn = () => {
    if (window.history.length > 1) navigate(-1);
    else navigate(fallback);
  };
  return <button className={`button return-button ${className}`.trim()} type="button" onClick={handleReturn}><ArrowLeft size={16} />{t('common.return')}</button>;
}

function Toast({ toast, onDismiss }) {
  const { t } = useI18n();
  if (!toast?.message) return null;
  return <div className={`toast ${toast.type || 'info'}`} role="status"><span>{toast.message}</span><button type="button" aria-label={t('toast.dismiss')} onClick={onDismiss}><X size={14} /></button></div>;
}

function VerificationHomePage({ startVerification, history, onRestoreRun, onHideHistoryRecord, workflowStep }) {
  const { t } = useI18n();
  const [input, setInput] = useState(SAMPLE_INPUT);
  const isBusy = workflowStep === 'running' || workflowStep === 'analyzing';

  function submitClaim() {
    const claim = input.trim();
    if (!claim) return;
    startVerification(claim);
    setInput(SAMPLE_INPUT);
  }
  return (
    <main className="verify-page">
      <div className="verify-page-content">
        <ReturnButton className="verify-return-button" />
        <div className="verify-home-grid">
          <section className="panel history-panel">
            <PanelHeader title={t('verify.history')} badge={history.length ? `${history.length}` : ''} />
            <div className="history-list">
              {history.length ? history.map((record) => (
                <div className="history-row" key={record.id}>
                  <button className="history-item" type="button" onClick={() => onRestoreRun(record)}>
                    <strong>{historyTitle(record)}</strong>
                    <span>{[labelText(record.verdict || 'draft'), historyTimestamp(record.updatedAt)].filter(Boolean).join(' · ')}</span>
                  </button>
                  <button className="history-delete-button" type="button" aria-label={t('verify.deleteHistoryAria')} title={t('verify.deleteHistoryTitle')} onClick={() => onHideHistoryRecord?.(record)}>
                    <Trash2 size={15} />
                  </button>
                </div>
              )) : <EmptyState title={t('verify.noHistory')} detail={t('verify.noHistoryDetail')} />}
            </div>
          </section>
          <section className="panel verify-start-panel">
            <PanelHeader title={t('verify.originalClaim')} />
            <div className="verify-start-body">
              <p className="step-note start-note">{t('verify.startNote')}</p>
              <textarea aria-label={t('verify.originalClaim')} className="claim-input verify-home-input" spellCheck="true" value={input} onChange={(event) => setInput(event.target.value)} maxLength={1000} placeholder={t('verify.inputPlaceholder')} disabled={isBusy} readOnly={isBusy} />
              <div className="claim-input-footer">
                <span>{input.length}/1000</span>
                <button className="button primary" disabled={isBusy || !input.trim()} onClick={submitClaim}>
                  <Search size={17} />{isBusy ? t('common.working') : t('home.start')}
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}

function VerifyPage(props) {
  const { t } = useI18n();
  const isBusy = props.workflowStep === 'running' || props.workflowStep === 'analyzing';
  const isInvalid = props.workflowStep === 'invalid';
  const hasCandidates = props.candidates.length > 0;
  return (
    <main className="verify-page">
      <div className="workspace">
        <section className="left-column">
          <ReturnButton fallback="/verify" className="run-back-button" />
          <section className="panel original-claim-panel">
            <PanelHeader title={t('verify.originalClaim')} badge={props.workflowStep === 'analyzing' ? t('verify.analyzingBadge') : ''} />
            <div className="original-claim-body">
              {props.workflowStep === 'analyzing' ? (
                <div className="analysis-status"><span className="pulse-dot" />{t('verify.analyzingStatus')}</div>
              ) : null}
              {isInvalid ? (
                <div className="analysis-status invalid"><span />{t('verify.noVerifiableFound')}</div>
              ) : null}
              <p>{props.originalClaim || t('verify.noOriginalClaim')}</p>
            </div>
          </section>
          {hasCandidates && !isInvalid ? (
            <section className="panel claim-panel">
              <PanelHeader title={t('verify.candidateClaims')} badge={t('verify.selectedCount', { count: props.selectedCount })} />
              <p className="step-note">{t('verify.candidateNote')}</p>
              <CandidateList candidates={props.candidates} selected={props.selected} toggleCandidate={props.toggleCandidate} disabled={isBusy || props.workflowStep !== 'select'} />
              {props.workflowStep === 'select' ? (
                <div className="claim-input-footer right-only">
                  <button className="button primary" onClick={props.verifySelected} disabled={!props.selectedCount}>
                    <Workflow size={17} />{t('verify.submitSelected')}
                  </button>
                </div>
              ) : null}
            </section>
          ) : null}

          {!isInvalid ? (
            <section className="panel claim-tree-panel">
              <PanelHeader title={t('verify.claimTree')} />
              <div className="left-panel-body">
                <ClaimStructureList jobs={props.jobs} workflowStep={props.workflowStep} />
              </div>
            </section>
          ) : null}
        </section>

        <section className="panel result-panel">
          <PanelHeader title={t('verify.verification')} badge={props.workflowStep === 'running' ? t('verify.running') : isInvalid ? t('verify.notStarted') : ''} />
          {isInvalid ? (
            <InvalidVerificationState message={props.activity} />
          ) : (
            <VerificationReport jobs={props.jobs} intentStatistics={props.intentStatistics} workflowStep={props.workflowStep} onCancelJob={props.cancelJob} onRetryJob={props.retryJob} discussion={props.discussion} setDiscussion={props.setDiscussion} onSendDiscussion={props.onSendDiscussion} />
          )}
        </section>
      </div>
    </main>
  );
}

function PanelHeader({ title, badge }) {
  return <div className="panel-header"><h2>{title}</h2>{badge ? <span className="badge">{badge}</span> : null}</div>;
}

function InvalidVerificationState({ message }) {
  const { t } = useI18n();
  return (
    <div className="invalid-verification-state">
      <EmptyState
        title={t('verify.invalidTitle')}
        detail={message || t('verify.invalidDetail')}
      />
    </div>
  );
}

function VerificationReport({ jobs, intentStatistics, workflowStep, onCancelJob, onRetryJob, discussion, setDiscussion, onSendDiscussion }) {
  const { t, language } = useI18n();
  const [activeResultTab, setActiveResultTab] = useState('summary');
  const discussionDisabled = !jobs.some(job => job.status === 'done') || workflowStep === 'running' || workflowStep === 'analyzing';
  return (
    <div className="verification-report">
      <section className="verification-main" aria-label={t('verify.verification')}>
        <section className="report-section result-tabs-section">
          <div className="result-tabs" role="tablist" aria-label={t('tabs.resultViews')}>
            <button className={activeResultTab === 'summary' ? 'active' : ''} type="button" role="tab" aria-selected={activeResultTab === 'summary'} onClick={() => setActiveResultTab('summary')}>{t('common.summary')}</button>
            <button className={activeResultTab === 'evidence' ? 'active' : ''} type="button" role="tab" aria-selected={activeResultTab === 'evidence'} onClick={() => setActiveResultTab('evidence')}>{t('common.evidence')}</button>
            <button className={activeResultTab === 'graph' ? 'active' : ''} type="button" role="tab" aria-selected={activeResultTab === 'graph'} onClick={() => setActiveResultTab('graph')}>{t('common.graph')}</button>
            <button className={activeResultTab === 'statistics' ? 'active' : ''} type="button" role="tab" aria-selected={activeResultTab === 'statistics'} onClick={() => setActiveResultTab('statistics')}>{t('stats.title')}</button>
          </div>
          <div className={`result-tab-panel ${activeResultTab}-panel`} role="tabpanel">
            {activeResultTab === 'summary' ? (
              <div className="summary-tab-content">
                <div className="report-heading"><span>{t('common.summary')}</span><small>{t('verify.summarySub')}</small></div>
                <p className="summary-disclaimer">{t('verify.disclaimer')}</p>
                <JobStack jobs={jobs} onCancelJob={onCancelJob} onRetryJob={onRetryJob} />
              </div>
            ) : activeResultTab === 'evidence' ? (
              <div className="evidence-tab-content">
                <div className="report-heading"><span>{t('verify.evidenceTabTitle')}</span><small>{t('verify.evidenceTabSub')}</small></div>
                <ClaimEvidenceList jobs={jobs} workflowStep={workflowStep} />
              </div>
            ) : activeResultTab === 'graph' ? (
              <div className="graph-tab-content">
                <div className="report-heading"><span>{t('common.graph')}</span><small>{t('verify.graphSub')}</small></div>
                <GraphCanvas jobs={jobs} />
              </div>
            ) : <VerificationStatistics jobs={jobs} intentStatistics={intentStatistics} language={language} t={t} />}
          </div>
        </section>
        <section className="report-section discussion-section">
          <div className="report-heading"><span>{t('verify.conclusion')}</span><small>{discussion?.busy ? t('verify.generating') : t('verify.askFollowUp')}</small></div>
          <DiscussionPanel discussion={discussion} setDiscussion={setDiscussion} onSend={onSendDiscussion} disabled={discussionDisabled} />
        </section>
      </section>
    </div>
  );
}

function ClaimStructureList({ jobs, workflowStep }) {
  const { t } = useI18n();
  if (!jobs.length) {
    const detail = workflowStep === 'select' ? t('verify.noClaimTreeSelect') : t('verify.noClaimTreeDetail');
    return <EmptyState title={t('verify.noClaimTree')} detail={detail} />;
  }
  return <div className="claim-structure-list">{jobs.map((job, index) => <article className="claim-structure-card" key={job.id || index}><div className="trace-title"><span>{t('verify.claimNumber', { number: index + 1 })}</span><strong>{job.claim}</strong></div><ClaimBreakdown job={job} compact /></article>)}</div>;
}

function ClaimEvidenceList({ jobs, workflowStep }) {
  const { t } = useI18n();
  const [selectedEvidence, setSelectedEvidence] = useState(null);
  if (!jobs.length) {
    const detail = workflowStep === 'select' ? t('verify.noTraceSelect') : t('verify.noTraceDetail');
    return <EmptyState title={t('verify.noTrace')} detail={detail} />;
  }
  const activeClaims = jobs.map((job) => ({ ...job, trace: buildTraceForJob(job) }));
  return (
    <>
      <div className="trace-list">{activeClaims.map((item, index) => <article className="trace-card" key={item.id || index}>
        <div className="trace-title"><span>{t('verify.claimNumber', { number: index + 1 })}</span><strong>{item.claim}</strong><small>{labelText(item.status || 'pending')}</small></div>
        {item.trace.subClaims.length ? <div className="subclaim-list">{item.trace.subClaims.map((claim) => <div className="subclaim-mini" key={claim.id}><span>{claim.label}</span><p>{claim.text}</p><small>{t('verify.parent', { label: claim.parentLabel || 'C0' })}</small></div>)}</div> : null}
        {item.trace.evidence.length ? <div className="trace-evidence">{item.trace.evidence.map((ev, evIndex) => <EvidenceMiniCard item={ev} key={ev.id || evIndex} onSelect={setSelectedEvidence} />)}</div> : <p className="trace-empty">{item.status === 'done' ? t('verify.noEvidenceAttached') : t('verify.evidenceAttaching')}</p>}
      </article>)}</div>
      <EvidenceDetailModal evidence={selectedEvidence} onClose={() => setSelectedEvidence(null)} />
    </>
  );
}

function EvidenceMiniCard({ item, onSelect }) {
  const { t } = useI18n();
  const meta = [labelText(item.stance || 'neutral'), item.source_name || item.source || item.source_type || '', item.credibility != null ? t('verify.credibility', { value: Number(item.credibility).toFixed(2) }) : ''].filter(Boolean).join(' · ');
  return <button className={`evidence-mini ${item.stance || 'neutral'}`} type="button" onClick={() => onSelect(item)}><strong>{item.title || t('verify.untitledEvidence')}</strong><small>{meta}</small>{item.url ? <small>{item.url}</small> : null}<p>{item.summary || item.text || item.detail || ''}</p></button>;
}

function EvidenceDetailModal({ evidence, onClose }) {
  const { t } = useI18n();
  useEffect(() => {
    if (!evidence) return undefined;
    const handleKey = (event) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [evidence, onClose]);

  if (!evidence) return null;
  const source = evidence.source_name || evidence.source || evidence.source_type || '';
  const fields = [
    [t('evidence.stance'), labelText(evidence.stance || 'neutral')],
    [t('common.source'), source],
    [t('verify.credibility', { value: '' }).trim(), evidence.credibility != null ? Number(evidence.credibility).toFixed(2) : ''],
    [t('evidence.url'), evidence.url || ''],
    [t('common.summary'), evidence.summary || ''],
    [t('evidence.text'), evidence.text || evidence.contents?.join('\n') || evidence.detail || ''],
  ].filter(([, value]) => value);

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section className="evidence-modal" role="dialog" tabIndex={-1} aria-modal="true" aria-label={t('verify.evidenceDetails')} onMouseDown={(event) => event.stopPropagation()}>
        <div className="evidence-modal-head">
          <div>
            <span>{t('common.evidence')}</span>
            <strong>{evidence.title || t('verify.untitledEvidence')}</strong>
          </div>
          <button className="icon-button" type="button" autoFocus onClick={onClose} aria-label={t('verify.closeEvidenceDetails')}><X size={16} /></button>
        </div>
        <div className="evidence-modal-body">
          {fields.map(([label, value]) => (
            <div className="evidence-detail-row" key={label}>
              <small>{label}</small>
              <p>{value}</p>
            </div>
          ))}
        </div>
        {/^https?:\/\//i.test(evidence.url) ? <a className="button primary evidence-source-link" href={evidence.url} target="_blank" rel="noreferrer"><ExternalLink size={16} />{t('verify.openSource')}</a> : null}
      </section>
    </div>
  );
}



function AppFooter() {
  const { t } = useI18n();
  return (
    <footer className="app-footer">
      <div>
        <span>TruthTrace</span>
        <small>{t('footer.description')}</small>
      </div>
      <nav aria-label={t('footer.links')}>
        <a href="https://cst.bit.edu.cn/" target="_blank" rel="noreferrer">{t('footer.bitSchool')}</a>
        <a href="https://www.liuailab.org/" target="_blank" rel="noreferrer">Civilised Agent Lab</a>
      </nav>
    </footer>
  );
}

function CandidateList({ candidates, selected, toggleCandidate, disabled }) {
  const { t } = useI18n();
  if (!candidates.length) {
    return <EmptyState title={t('verify.noCandidates')} detail={t('verify.noCandidatesDetail')} />;
  }
  return <div className="claim-list">{candidates.map((item) => (
    <label className={`claim-item ${disabled ? 'locked' : ''}`} key={item.id}>
      <input type="checkbox" checked={selected.has(item.id)} disabled={disabled} onChange={() => toggleCandidate(item.id)} />
      <span className="claim-body"><strong>{item.claim}</strong>{item.rationale ? <small>{item.rationale}</small> : null}</span>
    </label>
  ))}</div>;
}

function JobStack({ jobs, onCancelJob, onRetryJob }) {
  const { t } = useI18n();
  if (!jobs.length) return <EmptyState title={t('verify.noRun')} detail={t('verify.noRunDetail')} />;
  return <div className="job-stack">{jobs.map((job) => <JobCard job={job} onCancelJob={onCancelJob} onRetryJob={onRetryJob} key={job.id} />)}</div>;
}

function JobCard({ job, onCancelJob, onRetryJob }) {
  const { t } = useI18n();
  const confidencePercent = Math.round((job.confidence || 0) * 100);
  const confidenceValue = job.status === 'done' ? `${confidencePercent}%` : '-';
  const progressPercent = Math.round(job.progress ?? (job.status === 'done' ? 100 : 8));

  return (
    <article className="job-card">
      <div className="job-top"><strong>{job.claim}</strong><div className="job-actions"><span className={`verdict ${verdictClass(displayJobBadge(job).value)}`}>{displayJobBadge(job).label}</span>{job.status === 'done' ? <button className="button small" type="button" onClick={() => exportResult(job)}><Download size={15} />{t('job.export')}</button> : null}{onRetryJob && job.canRetry ? <button className="button small" type="button" onClick={() => onRetryJob(job)}>{t(job.checkpointStage ? 'job.resume' : 'job.retry')}</button> : null}{job.serverJobId && ['queued', 'running'].includes(job.status) ? <button className="button danger small" type="button" onClick={() => onCancelJob?.(job)}><X size={15} />{t('verify.stop')}</button> : null}</div></div>
      <div className="progress-row"><div className="progress"><span style={{ width: `${progressPercent}%` }} /></div><small>{progressPercent}%</small></div>
      <p className="job-note">{job.status === 'done' ? job.summary : (job.progressNote || phaseLabel(job.phase || job.status))}</p>
      <div className="metrics"><Metric label={t('common.confidence')} value={confidenceValue} /><Metric label={t('verify.toolCalls')} value={job.toolCalls || 0} /><Metric label={t('common.tokens')} value={job.tokens || 0} /></div>
    </article>
  );
}



function DiscussionPanel({ discussion, setDiscussion, disabled, onSend }) {
  const { t } = useI18n();
  const messagesEndRef = useRef(null);
  const messages = discussion?.messages || [];
  const submit = (event) => {
    event.preventDefault();
    onSend(discussion?.input || '');
  };
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ block: 'end' });
  }, [messages.length, discussion?.busy]);
  const inputDisabled = disabled || discussion?.busy || !messages.length;
  return (
    <section className="discussion-panel">
      <div className="discussion-messages">
        {messages.length ? messages.map((item, index) => <DiscussionBubble item={item} animate={item.role === 'assistant' && index === messages.length - 1 && !discussion?.busy} key={`${item.role}-${index}`} />) : <DiscussionBubble item={{ role: 'assistant', content: discussion?.placeholder || t('verify.discussionPlaceholder') }} animate={false} />}
        {discussion?.busy ? <div className="discussion-row assistant typing"><span className="discussion-avatar">TT</span><div className="discussion-message assistant"><p><span className="typing-dot" /><span className="typing-dot" /><span className="typing-dot" /></p></div></div> : null}
        <div ref={messagesEndRef} />
      </div>
      {discussion?.error ? <p className="discussion-error">{discussion.error}</p> : null}
      <form className="discussion-input" onSubmit={submit}>
        <input aria-label={t('verify.discussionInput')} value={discussion?.input || ''} onChange={(event) => setDiscussion((current) => ({ ...current, input: event.target.value }))} placeholder={t('verify.discussionInput')} disabled={inputDisabled} />
        <button className="button primary small" type="submit" disabled={inputDisabled || !(discussion?.input || '').trim()}>{t('verify.send')}</button>
      </form>
    </section>
  );
}

function DiscussionBubble({ item, animate }) {
  const role = item.role === 'assistant' ? 'assistant' : 'user';
  return <div className={`discussion-row ${role}`}>{role === 'assistant' ? <span className="discussion-avatar">TT</span> : null}<div className={`discussion-message ${role}`}><TypewriterMarkdown text={item.content} animate={animate} /></div></div>;
}

function TypewriterMarkdown({ text, animate }) {
  const fullText = String(text || '');
  const [visibleText, setVisibleText] = useState(animate ? '' : fullText);
  useEffect(() => {
    if (!animate) {
      setVisibleText(fullText);
      return undefined;
    }
    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
    if (reduceMotion) {
      setVisibleText(fullText);
      return undefined;
    }
    setVisibleText('');
    let index = 0;
    const timer = window.setInterval(() => {
      index = Math.min(fullText.length, index + 3);
      setVisibleText(fullText.slice(0, index));
      if (index >= fullText.length) window.clearInterval(timer);
    }, 14);
    return () => window.clearInterval(timer);
  }, [animate, fullText]);
  const isTyping = animate && visibleText.length < fullText.length;
  return <><MarkdownContent text={visibleText} />{isTyping ? <span className="typing-cursor" aria-hidden="true">|</span> : null}</>;
}

function MarkdownContent({ text }) {
  return <div className="markdown-content">{parseMarkdownBlocks(text || '').map((block, index) => renderMarkdownBlock(block, index))}</div>;
}

function parseMarkdownBlocks(text) {
  const lines = String(text || '').replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let paragraph = [];
  let list = [];
  let code = null;
  const flushParagraph = () => {
    if (paragraph.length) blocks.push({ type: 'paragraph', text: paragraph.join('\n') });
    paragraph = [];
  };
  const flushList = () => {
    if (list.length) blocks.push({ type: 'list', items: list });
    list = [];
  };
  lines.forEach((line) => {
    if (line.trim().startsWith('```')) {
      if (code) {
        blocks.push({ type: 'code', text: code.join('\n') });
        code = null;
      } else {
        flushParagraph();
        flushList();
        code = [];
      }
      return;
    }
    if (code) {
      code.push(line);
      return;
    }
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      flushList();
      blocks.push({ type: 'heading', level: heading[1].length, text: heading[2] });
      return;
    }
    const bullet = line.match(/^\s*(?:[-*+]\s+|\d+\.\s+)(.+)$/);
    if (bullet) {
      flushParagraph();
      list.push(bullet[1]);
      return;
    }
    if (!line.trim()) {
      flushParagraph();
      flushList();
      return;
    }
    flushList();
    paragraph.push(line);
  });
  flushParagraph();
  flushList();
  if (code) blocks.push({ type: 'code', text: code.join('\n') });
  return blocks.length ? blocks : [{ type: 'paragraph', text: '' }];
}

function renderMarkdownBlock(block, key) {
  if (block.type === 'heading') {
    const Tag = block.level === 1 ? 'h4' : 'h5';
    return <Tag key={key}>{renderInlineMarkdown(block.text, `${key}-h`)}</Tag>;
  }
  if (block.type === 'list') return <ul key={key}>{block.items.map((item, index) => <li key={index}>{renderInlineMarkdown(item, `${key}-${index}`)}</li>)}</ul>;
  if (block.type === 'code') return <pre key={key}><code>{block.text}</code></pre>;
  return <p key={key}>{renderInlineMarkdown(block.text, `${key}-p`)}</p>;
}

function renderInlineMarkdown(text, keyPrefix) {
  const pattern = /(\[[^\]]+\]\([^\s)]+\)|`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_)/g;
  const parts = String(text || '').split(pattern).filter((part) => part !== '');
  return parts.map((part, index) => {
    const key = `${keyPrefix}-${index}`;
    const link = part.match(/^\[([^\]]+)\]\(([^\s)]+)\)$/);
    if (link) return <a href={link[2]} target="_blank" rel="noreferrer" key={key}>{link[1]}</a>;
    if (part.startsWith('`') && part.endsWith('`')) return <code key={key}>{part.slice(1, -1)}</code>;
    if ((part.startsWith('**') && part.endsWith('**')) || (part.startsWith('__') && part.endsWith('__'))) return <strong key={key}>{part.slice(2, -2)}</strong>;
    if ((part.startsWith('*') && part.endsWith('*')) || (part.startsWith('_') && part.endsWith('_'))) return <em key={key}>{part.slice(1, -1)}</em>;
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}


function ClaimBreakdown({ job }) {
  const { t } = useI18n();
  const tree = enrichClaimTreeVerdicts(job.claimTree || claimTreeFromGraph(job.graph) || claimTreeFromGraph(job.streamGraph), job);
  if (!tree || !Array.isArray(tree.children) || !tree.children.length) {
    return <div className="claim-breakdown empty">{t('verify.noSubclaimNeeded')}</div>;
  }
  return (
    <div className="claim-breakdown">
      <div className="breakdown-title">{t('verify.claimDecomposition')}</div>
      <div className="breakdown-source">{renderSpanText(tree.text || job.claim, tree.children)}</div>
      <ClaimTree children={tree.children} depth={1} labels={claimTreeLabels(tree)} parentLabel="C0" />
    </div>
  );
}

function ClaimTree({ children, depth, labels, parentLabel = 'C0' }) {
  if (!children.length) return null;
  return <div className={`claim-tree depth-${depth}`}>{children.map((child, index) => {
    const verdict = child.evidenceVerdict || 'pending';
    const label = claimTreeLabelFor(labels, child, `C${index + 1}`);
    const meta = [tt('verify.parent', { label: parentLabel }), child.dimension, child.span ? `${child.span.start}-${child.span.end}` : ''].filter(Boolean).join(' · ');
    return (
      <div className={`claim-tree-node ${verdict}`} key={child.node_id || child.claim_id || `${parentLabel}-${index}`}>
        <div className="claim-tree-row-head"><strong>{label}</strong><span className={`tree-verdict ${verdict}`}>{claimVerdictLabel(verdict)}</span></div>
        <p>{child.text}</p>
        <small>{meta}</small>
        {child.children?.length ? <ClaimTree children={child.children} depth={depth + 1} labels={labels} parentLabel={label} /> : null}
      </div>
    );
  })}</div>;
}

function claimTreeLabels(tree) {
  const labels = new Map();
  let index = 0;
  const visit = (node) => {
    if (!node) return;
    labels.set(claimTreeNodeKey(node), `C${index}`);
    index += 1;
    (node.children || []).forEach(visit);
  };
  visit(tree);
  return labels;
}

function claimTreeNodeKey(node) {
  return String(node?.node_id || node?.claim_id || node?.text || '');
}

function claimTreeLabelFor(labels, node, fallback = 'C?') {
  return labels?.get(claimTreeNodeKey(node)) || fallback;
}

function claimTreeParentLabels(tree, labels = claimTreeLabels(tree)) {
  const parentLabels = new Map();
  const visit = (node, parentLabel = null) => {
    if (!node) return;
    const nodeKey = claimTreeNodeKey(node);
    if (parentLabel) parentLabels.set(nodeKey, parentLabel);
    const label = labels.get(nodeKey) || parentLabel || 'C0';
    (node.children || []).forEach((child) => visit(child, label));
  };
  visit(tree);
  return parentLabels;
}


function enrichClaimTreeVerdicts(tree, job) {
  if (!tree) return tree;
  const aggregationByClaim = claimAggregationMap(job);
  const apply = (node) => {
    const children = (node.children || []).map(apply);
    const aggregatedVerdict = node.node_id ? claimVerdictFromAggregation(aggregationByClaim.get(node.node_id)) : '';
    const evidenceVerdict = aggregatedVerdict || 'pending';
    return { ...node, evidenceVerdict, children };
  };
  return apply(tree);
}

function claimAggregationMap(job) {
  const output = new Map(Object.entries(job.claimAggregations || {}));
  const root = job.aggregation;
  if (root?.node_id) output.set(root.node_id, root);
  return output;
}

function claimVerdictFromAggregation(aggregation) {
  if (!aggregation || typeof aggregation !== 'object') return '';
  const label = String(aggregation.label || aggregation.verdict || aggregation.status || '').toLowerCase();
  if (!label || label === 'pending') return '';
  if (label === 'true' || label === 'mostly_true') return 'supported';
  if (label === 'half_true') return 'mixed';
  if (label === 'false' || label === 'mostly_false') return 'refuted';
  if (label === 'uncertain' || label === 'unknown' || label === 'no_evidence') return 'insufficient';
  if (label.includes('false')) return 'refuted';
  if (label.includes('true')) return label.includes('half') ? 'mixed' : 'supported';
  return 'insufficient';
}

function claimVerdictLabel(verdict) {
  if (verdict === 'refuted') return tt('claimVerdict.refuted');
  if (verdict === 'supported') return tt('claimVerdict.supported');
  if (verdict === 'mixed') return tt('claimVerdict.mixed');
  if (verdict === 'insufficient') return tt('claimVerdict.insufficient');
  return tt('claimVerdict.pending');
}

function renderSpanText(text, children) {
  const source = String(text || '');
  const spans = (children || [])
    .map((child, index) => {
      const start = Number(child.span?.start);
      const rawEnd = Number(child.span?.end);
      return { child, index, start, end: normalizeSpanEnd(source, start, rawEnd) };
    })
    .filter((item) => Number.isFinite(item.start) && Number.isFinite(item.end) && item.end > item.start && item.start >= 0 && item.end <= source.length)
    .sort((a, b) => a.start - b.start || b.end - a.end);
  if (!spans.length) return <p>{source}</p>;
  const parts = [];
  let cursor = 0;
  spans.forEach((span) => {
    if (span.start < cursor) return;
    if (span.start > cursor) parts.push(<span key={`text-${cursor}`}>{source.slice(cursor, span.start)}</span>);
    parts.push(<mark className={`span-mark ${span.child.evidenceVerdict || 'pending'}`} key={`mark-${span.start}-${span.end}`}>{source.slice(span.start, span.end)}</mark>);
    cursor = span.end;
  });
  if (cursor < source.length) parts.push(<span key={`text-${cursor}`}>{source.slice(cursor)}</span>);
  return <p>{parts}</p>;
}

function normalizeSpanEnd(source, start, rawEnd) {
  if (!Number.isFinite(start) || !Number.isFinite(rawEnd)) return rawEnd;
  if (rawEnd < 0 || rawEnd >= source.length) return rawEnd;
  const nextChar = source[rawEnd];
  if (!nextChar || /\s/.test(nextChar)) return rawEnd;
  return Math.min(source.length, rawEnd + 1);
}

function Metric({ label, value }) {
  return <span className="metric"><small>{label}</small><strong>{value}</strong></span>;
}

function EmptyState({ title, detail }) {
  return <div className="empty-state"><div className="empty-icon" /><strong>{title}</strong><span>{detail}</span></div>;
}

function GraphCanvas({ jobs }) {
  const { t } = useI18n();
  const containerRef = useRef(null);
  const graphRef = useRef(null);
  const [size, setSize] = useState({ width: 860, height: 320 });
  const [hovered, setHovered] = useState(null);
  const graphCacheRef = useRef({ nodes: new Map(), fitted: false });
  const fitStateRef = useRef({ key: '', width: 0, height: 0 });
  const draggingNodeRef = useRef(null);
  const graphDataKey = useMemo(() => graphDataSignature(jobs), [jobs]);
  const data = useMemo(() => buildGraphData(jobs, graphCacheRef.current), [graphDataKey]);

  useEffect(() => {
    const node = containerRef.current;
    if (!node) return;
    const update = () => {
      const rect = node.getBoundingClientRect();
      setSize({ width: Math.max(360, Math.floor(rect.width)), height: Math.max(280, Math.floor(rect.height)) });
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(node);
    const raf = requestAnimationFrame(update);
    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
    };
  }, [data.nodes.length > 0]);

  useEffect(() => {
    if (!data.nodes.length) {
      graphCacheRef.current.fitted = false;
      fitStateRef.current = { key: '', width: 0, height: 0 };
      return;
    }
    if (graphRef.current) {
      graphRef.current.d3Force('charge')?.strength(0);
      graphRef.current.d3Force('link')?.distance((link) => String(link.relation || '').toLowerCase().includes('child') ? 82 : 112).strength(0);
      graphRef.current.d3VelocityDecay?.(0.82);
      graphRef.current.d3AlphaDecay?.(0);
      const previous = fitStateRef.current;
      const sizeChanged = Math.abs(previous.width - size.width) > 24 || Math.abs(previous.height - size.height) > 24;
      const needsFit = previous.key !== data.fitKey || sizeChanged;
      if (needsFit) {
        fitStateRef.current = { key: data.fitKey, width: size.width, height: size.height };
        graphRef.current.d3ReheatSimulation?.();
        window.setTimeout(() => fitGraphView(graphRef.current, data.nodes, size, 300), 120);
      }
    }
  }, [data.fitKey, size.width, size.height]);

  useEffect(() => {
    let frame = 0;
    const animate = () => {
      if (data.nodes.length) {
        applyGraphMotion(data.nodes, { resolveOverlaps: !draggingNodeRef.current });
        graphRef.current?.refresh?.();
      }
      frame = requestAnimationFrame(animate);
    };
    frame = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frame);
  }, [data.fitKey]);

  if (!data.nodes.length) {
    return <div className="graph-empty"><div className="graph-orbit"><span /><span /><span /></div><strong>{t('verify.noGraph')}</strong><small>{t('verify.noGraphDetail')}</small></div>;
  }

  const fitGraph = () => fitGraphView(graphRef.current, data.nodes, size, 300);
  const zoomGraph = (factor) => {
    const graph = graphRef.current;
    if (!graph?.zoom) return;
    const current = Number(graph.zoom()) || 1;
    const next = Math.max(0.45, Math.min(2.4, current * factor));
    graph.zoom(next, 220);
  };
  const handleNodeDrag = (node) => {
    draggingNodeRef.current = node;
    node.fx = node.x;
    node.fy = node.y;
  };
  const handleNodeDragEnd = (node) => {
    draggingNodeRef.current = null;
    node.homeX = node.x || 0;
    node.homeY = node.y || 0;
    node.fx = node.x;
    node.fy = node.y;
    node.userFixed = true;
    resolveGraphOverlaps(data.nodes, 8, true);
    graphRef.current?.refresh?.();
  };

  return (
    <div className="graph-wrap" ref={containerRef}>
      <button className="graph-fit-button" type="button" onClick={fitGraph} aria-label={t('verify.fitGraph')}><Maximize2 size={15} /></button>
      <div className="graph-zoom-controls" aria-label={t('verify.graphZoomControls')}>
        <button type="button" onClick={() => zoomGraph(1.18)} aria-label={t('verify.zoomIn')}><ZoomIn size={15} /></button>
        <button type="button" onClick={() => zoomGraph(0.84)} aria-label={t('verify.zoomOut')}><ZoomOut size={15} /></button>
      </div>
      <ForceGraph2D
        ref={graphRef}
        graphData={data}
        width={size.width}
        height={size.height}
        backgroundColor="#f3faff"
        nodeRelSize={5}
        nodeLabel={() => ''}
        enableNodeDrag
        enableZoomInteraction={false}
        enablePanInteraction
        autoPauseRedraw={false}
        linkDirectionalParticles={(link) => link.relation === 'support' || link.relation === 'refute' ? 4 : 2}
        linkDirectionalParticleWidth={(link) => link.relation === 'support' || link.relation === 'refute' ? 3.8 : 2.4}
        linkDirectionalParticleSpeed={0.0032}
        linkDirectionalParticleColor={linkColor}
        linkColor={linkColor}
        linkWidth={(link) => link.relation === 'support' || link.relation === 'refute' ? 2.6 : 1.6}
        nodeCanvasObject={(node, ctx, globalScale) => drawForceNode(node, ctx, globalScale)}
        nodePointerAreaPaint={(node, color, ctx) => {
          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.size || 10, 0, 2 * Math.PI, false);
          ctx.fill();
        }}
        onNodeHover={(node) => setHovered(node ? nodeWithScreenPosition(node, graphRef.current) : null)}
        onNodeClick={(node) => setHovered(node ? nodeWithScreenPosition(node, graphRef.current) : null)}
        onNodeDrag={handleNodeDrag}
        onNodeDragEnd={handleNodeDragEnd}
        cooldownTicks={Infinity}
        warmupTicks={24}
      />
      {hovered ? <div className="graph-tooltip floating" style={{ left: hovered.tooltipX, top: hovered.tooltipY }}><strong className="graph-tooltip-title"><GraphTooltipLabel label={hovered.label} /> · {hovered.title || labelText(hovered.type)}</strong><small>{labelText(hovered.type)}{hovered.url ? ` · ${hovered.url}` : ''}</small><span>{hovered.detail}</span></div> : null}
    </div>
  );
}


function GraphTooltipLabel({ label }) {
  const parts = parseGraphLabel(label || '');
  if (!parts.sup && !parts.sub) return <span>{label}</span>;
  return <span className="graph-html-label"><span>{parts.base}</span><span className="graph-html-label-scripts"><sup>{parts.sup}</sup><sub>{parts.sub}</sub></span></span>;
}

function graphDataSignature(jobs) {
  return jobs.map((job) => {
    const graph = job.streamGraph || job.graph || {};
    const nodes = Array.isArray(graph.nodes) ? graph.nodes : [];
    const edges = Array.isArray(graph.edges) ? graph.edges : [];
    const evidenceCount = Array.isArray(job.evidence) ? job.evidence.length : 0;
    return [job.id || job.serverJobId || job.claim, job.status, nodes.length, edges.length, evidenceCount].join(':');
  }).join('|');
}

function buildGraphData(jobs, cache) {
  const nodes = [];
  const links = [];
  const seen = new Set();
  const currentIds = new Set();
  const rootCount = Math.max(1, jobs.length);
  const orderedJobs = jobs.map((job, index) => ({ ...job, rootIndex: job.rootIndex ?? index }));

  const addNode = (node, position) => {
    if (!node.id || seen.has(node.id)) return;
    seen.add(node.id);
    currentIds.add(node.id);
    const cached = cache.nodes.get(node.id);
    const next = cached
      ? { ...cached, ...node, createdAt: cached.createdAt, x: cached.x, y: cached.y, vx: cached.vx, vy: cached.vy, fx: cached.fx, fy: cached.fy, homeX: cached.homeX ?? position.x, homeY: cached.homeY ?? position.y }
      : { createdAt: performance.now(), x: position.x, y: position.y, vx: 0, vy: 0, homeX: position.x, homeY: position.y, ...node };
    cache.nodes.set(node.id, next);
    nodes.push(next);
  };

  orderedJobs.forEach((job, jobOrderIndex) => {
    const rootIndex = job.rootIndex ?? jobOrderIndex;
    const graphPayload = job.streamGraph || job.graph || {};
    const graphNodes = Array.isArray(graphPayload.nodes) ? graphPayload.nodes : [];
    const graphEdges = Array.isArray(graphPayload.edges) ? graphPayload.edges : [];
    const namespace = job.id || `job-${rootIndex}`;
    const namespaceId = (id) => `${namespace}:${id}`;

    if (graphNodes.length) {
      const claimIds = graphNodes.filter((node) => String(node.node_type || node.type || '').toLowerCase().includes('claim')).map((node) => String(node.node_id || node.id));
      const allEvidenceNodes = graphNodes.filter((node) => String(node.node_type || node.type || '').toLowerCase().includes('evidence'));
      const visibleEvidenceCount = job.status === 'revealing' ? (job.evidence || []).length : allEvidenceNodes.length;
      const visibleEvidenceIds = new Set(allEvidenceNodes.slice(0, visibleEvidenceCount).map((node) => String(node.node_id || node.id)));
      const evidenceIds = allEvidenceNodes.map((node) => String(node.node_id || node.id));

      graphNodes.forEach((node, nodeIndex) => {
        const rawType = String(node.node_type || node.type || node.kind || '').toLowerCase();
        const type = rawType.includes('evidence') ? 'evidence' : rawType.includes('claim') ? 'claim' : 'neutral';
        const rawNodeId = String(node.node_id || node.id || `${job.id}-node-${nodeIndex}`);
        if (type === 'evidence' && !visibleEvidenceIds.has(rawNodeId)) return;
        const claimIndex = Math.max(0, claimIds.indexOf(rawNodeId));
        const evidenceIndex = Math.max(0, evidenceIds.indexOf(rawNodeId));
        const parsed = parseGraphNodePayload(node, type, job.claim);
        const localIndex = type === 'evidence' ? evidenceIndex : claimIndex;
        const label = graphNodeDisplayLabel(type, rootIndex, localIndex, rootCount);
        addNode({
          id: namespaceId(rawNodeId),
          rawId: rawNodeId,
          rootIndex,
          localIndex,
          type,
          label,
          labelParts: { base: label, sup: '', sub: '' },
          title: parsed.title,
          detail: parsed.detail,
          url: parsed.url,
          relation: relationForEvidence(rawNodeId, graphEdges),
          size: type === 'claim' ? 11 : 8,
        }, graphPosition(type, rootIndex, localIndex, rootCount));
      });

      graphEdges.forEach((edge, edgeIndex) => {
        const rawSource = String(edge.source_node_id || edge.source || edge.source_id || edge.from || '');
        const rawTarget = String(edge.target_node_id || edge.target || edge.target_id || edge.to || '');
        const relation = edge.relation || edge.type || `edge-${edgeIndex}`;
        const endpoints = displayLinkEndpoints(rawSource, rawTarget, relation, namespaceId, cache.nodes);
        if (endpoints.source && endpoints.target && seen.has(endpoints.source) && seen.has(endpoints.target)) addGraphLink(links, { ...endpoints, relation });
      });
      return;
    }

  });

  for (const id of Array.from(cache.nodes.keys())) {
    if (!currentIds.has(id)) cache.nodes.delete(id);
  }
  resolveGraphOverlaps(nodes, 8, true);
  return { nodes, links, fitKey: `${orderedJobs.map((job) => job.id || job.serverJobId || job.claim).join('|')}::${nodes.length}:${links.length}` };
}

function addGraphLink(links, link) {
  if (!link.source || !link.target || link.source === link.target) return;
  const key = `${link.source}->${link.target}:${link.relation || ''}`;
  if (links.some((item) => `${item.source}->${item.target}:${item.relation || ''}` === key)) return;
  links.push(link);
}

function graphNodeDisplayLabel(type, rootIndex, localIndex, rootCount) {
  const prefix = rootCount > 1 ? `R${rootIndex + 1}-` : '';
  if (type === 'claim') return `${prefix}C${Math.max(0, localIndex)}`;
  if (type === 'evidence') return `${prefix}E${Math.max(1, localIndex + 1)}`;
  return `${prefix}N${Math.max(0, localIndex)}`;
}

function displayLinkEndpoints(rawSource, rawTarget, relation, namespaceId, nodeCache) {
  const source = namespaceId(rawSource);
  const target = namespaceId(rawTarget);
  const relationText = String(relation || '').toLowerCase();
  const sourceNode = nodeCache.get(source);
  const targetNode = nodeCache.get(target);
  if (relationText.includes('child') || relationText.includes('parent')) return { source: target, target: source };
  if (sourceNode?.type === 'claim' && targetNode?.type === 'evidence') return { source: target, target: source };
  return { source, target };
}

function graphPosition(type, rootIndex, localIndex, rootCount) {
  const laneGap = rootCount > 3 ? 112 : rootCount > 1 ? 132 : 120;
  const laneY = (rootIndex - (rootCount - 1) / 2) * laneGap;
  if (type === 'claim') {
    const angle = -Math.PI / 2 + localIndex * 1.18;
    const radius = localIndex ? 58 + localIndex * 12 : 0;
    return { x: -58 + Math.cos(angle) * radius, y: laneY + Math.sin(angle) * radius };
  }
  if (type === 'evidence') {
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));
    const angle = localIndex * goldenAngle + rootIndex * 0.72;
    const ring = Math.floor(localIndex / 7);
    const radius = 92 + ring * 44 + (localIndex % 3) * 9;
    return { x: 28 + Math.cos(angle) * radius, y: laneY + Math.sin(angle) * radius * 0.78 };
  }
  const angle = localIndex * 1.9;
  return { x: Math.cos(angle) * 96, y: laneY + Math.sin(angle) * 72 };
}

function applyGraphMotion(nodes, options = {}) {
  const now = performance.now();
  const resolveOverlaps = options.resolveOverlaps !== false;
  nodes.forEach((node, index) => {
    const radius = node.size || 8;
    node.collisionRadius = radius + 16;
    if (node.userFixed) return;
    if (node.driftSeed == null) node.driftSeed = (index + 1) * 1.618;
    if (node.homeX == null) node.homeX = node.x || 0;
    if (node.homeY == null) node.homeY = node.y || 0;

    const orbit = 9 + (node.driftSeed % 5);
    const targetX = node.homeX + Math.sin(now / 1550 + node.driftSeed) * orbit;
    const targetY = node.homeY + Math.cos(now / 1850 + node.driftSeed * 1.37) * orbit;
    node.x = (node.x || 0) + (targetX - (node.x || 0)) * 0.075;
    node.y = (node.y || 0) + (targetY - (node.y || 0)) * 0.075;
    node.vx = 0;
    node.vy = 0;

    const dx = (node.x || 0) - node.homeX;
    const dy = (node.y || 0) - node.homeY;
    const drift = Math.hypot(dx, dy);
    const maxDrift = 22;
    if (drift > maxDrift) {
      const scale = maxDrift / drift;
      node.x = node.homeX + dx * scale;
      node.y = node.homeY + dy * scale;
    }
  });

  if (resolveOverlaps) resolveGraphOverlaps(nodes, 1, false);
}

function resolveGraphOverlaps(nodes, passes = 2, adjustHome = false) {
  for (let pass = 0; pass < passes; pass += 1) {
    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        const a = nodes[i];
        const b = nodes[j];
        const minDistance = (a.collisionRadius || ((a.size || 8) + 16)) + (b.collisionRadius || ((b.size || 8) + 16));
        let dx = (b.x || 0) - (a.x || 0);
        let dy = (b.y || 0) - (a.y || 0);
        let distance = Math.hypot(dx, dy);
        if (distance >= minDistance) continue;
        if (distance < 0.01) {
          const angle = ((i + 1) * 2.399963 + j) % (Math.PI * 2);
          dx = Math.cos(angle);
          dy = Math.sin(angle);
          distance = 1;
        }
        const overlap = (minDistance - distance) / distance;
        const pushX = dx * overlap * 0.5;
        const pushY = dy * overlap * 0.5;
        if (!a.userFixed) {
          a.x = (a.x || 0) - pushX;
          a.y = (a.y || 0) - pushY;
          if (adjustHome) {
            a.homeX = (a.homeX ?? a.x) - pushX;
            a.homeY = (a.homeY ?? a.y) - pushY;
          }
        }
        if (!b.userFixed) {
          b.x = (b.x || 0) + pushX;
          b.y = (b.y || 0) + pushY;
          if (adjustHome) {
            b.homeX = (b.homeX ?? b.x) + pushX;
            b.homeY = (b.homeY ?? b.y) + pushY;
          }
        }
      }
    }
  }
}


function fitGraphView(graph, nodes, size = {}, duration = 300) {
  if (!graph || !nodes.length) return;
  const viewportWidth = Math.max(360, size.width || graph.width?.() || 860);
  const viewportHeight = Math.max(280, size.height || graph.height?.() || 520);
  const xs = nodes.map((node) => Number(node.x || 0));
  const ys = nodes.map((node) => Number(node.y || 0));
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;
  const boundsWidth = Math.max(nodes.length <= 3 ? 120 : 180, maxX - minX + 150);
  const boundsHeight = Math.max(nodes.length <= 3 ? 100 : 150, maxY - minY + 150);
  const availableWidth = Math.max(220, viewportWidth - 56);
  const availableHeight = Math.max(180, viewportHeight - 56);
  const maxZoom = nodes.length <= 3 ? 1.85 : nodes.length > 90 ? 0.86 : 1.06;
  const minZoom = nodes.length <= 3 ? 0.78 : nodes.length > 90 ? 0.16 : nodes.length > 40 ? 0.24 : 0.34;
  const zoom = Math.max(minZoom, Math.min(maxZoom, availableWidth / boundsWidth, availableHeight / boundsHeight));
  graph.centerAt(centerX, centerY, duration);
  graph.zoom(zoom, duration);
}

function parseGraphNodePayload(node, type, fallbackClaim) {
  if (type === 'claim') {
    const claim = node.claim || {};
    const text = claim.text || claim.claim || claim.statement || node.text || fallbackClaim;
    return { title: tt('common.claim'), detail: text || tt('graph.claimNode'), url: '' };
  }
  if (type === 'evidence') {
    const evidence = node.evidence || {};
    const title = evidence.title || evidence.source_name || node.title || tt('common.evidence');
    const source = evidence.source_name || evidence.source_type || '';
    const credibility = evidence.credibility != null ? `${tt('common.confidence')}: ${Number(evidence.credibility).toFixed(2)}.` : '';
    const base = evidence.summary || evidence.text || node.summary || evidence.url || tt('graph.evidenceNode');
    const detail = [source ? `${tt('common.source')}: ${source}.` : '', credibility, base].filter(Boolean).join(' ');
    return { title, detail, url: evidence.url || node.url || '', source, credibility: evidence.credibility };
  }
  return { title: node.label || tt('graph.node'), detail: node.text || node.summary || fallbackClaim || tt('graph.graphNode'), url: '' };
}

function buildTraceForJob(job) {
  const graph = job.graph || job.streamGraph;
  const graphNodes = graph?.nodes || [];
  const claimNodes = graphNodes.filter((node) => String(node.node_type || node.type || '').toLowerCase().includes('claim'));
  const evidenceNodes = graphNodes.filter((node) => String(node.node_type || node.type || '').toLowerCase().includes('evidence'));
  const tree = claimTreeFromGraph(job.graph) || claimTreeFromGraph(job.streamGraph);
  const labels = claimTreeLabels(tree);
  const parentLabels = claimTreeParentLabels(tree, labels);
  const subClaims = claimNodes.slice(1).map((node, index) => ({
    id: node.node_id || `subclaim-${index}`,
    label: labels.get(String(node.node_id || node.id)) || `C${index + 1}`,
    parentLabel: parentLabels.get(String(node.node_id || node.id)) || 'C0',
    text: parseGraphNodePayload(node, 'claim', job.claim).detail,
  }));
  const graphEvidence = evidenceNodes.map((node, index) => {
    const parsed = parseGraphNodePayload(node, 'evidence', job.claim);
    return { ...(node.evidence || {}), id: node.node_id || `evidence-${index}`, title: parsed.title, summary: node.evidence?.summary || parsed.detail, text: node.evidence?.text || '', detail: parsed.detail, url: parsed.url, source: parsed.source, source_name: node.evidence?.source_name || parsed.source, source_type: node.evidence?.source_type || '', credibility: parsed.credibility, stance: relationForEvidence(node.node_id, graph?.edges) };
  });
  return { subClaims, evidence: (job.evidence || []).length ? job.evidence : graphEvidence };
}

function relationForEvidence(nodeId, edges = []) {
  const edge = (Array.isArray(edges) ? edges : []).find((item) => String(item.target_node_id || item.target || '') === String(nodeId));
  const relation = String(edge?.relation || 'neutral').toLowerCase();
  if (relation.includes('support')) return 'support';
  if (relation.includes('refute')) return 'refute';
  return 'neutral';
}

function linkColor(link) {
  const truth = String(link.truthStatus || link.truth_status || '').toLowerCase();
  if (truth === 'true') return 'rgba(47, 157, 114, 0.82)';
  if (truth === 'false') return 'rgba(214, 95, 77, 0.86)';
  if (truth === 'unknown') return 'rgba(110, 135, 151, 0.58)';
  const relation = String(link.relation || '').toLowerCase();
  if (relation.includes('support')) return 'rgba(47, 157, 114, 0.78)';
  if (relation.includes('refute')) return 'rgba(214, 95, 77, 0.82)';
  if (relation === 'from_source') return 'rgba(116, 141, 154, 0.7)';
  if (relation.includes('child') || relation.includes('parent')) return 'rgba(21, 94, 138, 0.42)';
  return 'rgba(110, 135, 151, 0.48)';
}

function nodeWithScreenPosition(node, graph) {
  const coords = graph?.graph2ScreenCoords ? graph.graph2ScreenCoords(node.x || 0, node.y || 0) : { x: 18, y: 18 };
  const width = graph?.width?.() || 900;
  const height = graph?.height?.() || 520;
  const tooltipWidth = Math.min(360, Math.max(260, width - 24));
  const tooltipHeight = Math.min(220, Math.max(140, height - 24));
  const gap = 14;
  const margin = 12;
  const spaceRight = width - coords.x - gap - margin;
  const spaceLeft = coords.x - gap - margin;
  const spaceBelow = height - coords.y - gap - margin;
  const spaceAbove = coords.y - gap - margin;
  const preferLeft = spaceRight < tooltipWidth && spaceLeft > spaceRight;
  const preferAbove = spaceBelow < tooltipHeight && spaceAbove > spaceBelow;
  const rawX = preferLeft ? coords.x - tooltipWidth - gap : coords.x + gap;
  const rawY = preferAbove ? coords.y - tooltipHeight - gap : coords.y + gap;
  return {
    ...node,
    tooltipX: Math.max(margin, Math.min(width - tooltipWidth - margin, rawX)),
    tooltipY: Math.max(margin, Math.min(height - tooltipHeight - margin, rawY)),
  };
}


function statusToPhase(status) {
  const text = String(status || '').toLowerCase();
  if (text === 'queued') return 'preparing';
  if (text === 'running') return 'retrieving';
  if (text === 'revealing') return 'finalizing';
  if (text === 'done') return 'done';
  if (text === 'failed' || text === 'cancelled') return 'finalizing';
  return undefined;
}

function phaseLabel(phase) {
  const text = String(phase || '').toLowerCase();
  if (text === 'preparing' || text === 'queued') return tt('phase.preparing');
  if (text === 'retrieving' || text === 'running') return tt('phase.retrieving');
  if (text === 'analyzing') return tt('phase.analyzing');
  if (text === 'finalizing' || text === 'revealing') return tt('phase.finalizing');
  return tt('phase.inProgress');
}

function drawForceNode(node, ctx, globalScale) {
  const radius = node.size || 8;
  const colors = {
    event: ['#f5e8ff', '#9159b5'],
    claim: ['#cbeeff', '#155e8a'],
    entity: ['#dff8ea', '#2f9d72'],
    support: ['#fff2b8', '#c48a18'],
    refute: ['#fff2b8', '#c48a18'],
    neutral: ['#edf6fb', '#6e8797'],
    evidence: ['#fff2b8', '#c48a18'],
    source: ['#eef3f6', '#6e8797'],
    job: ['#e8f0ff', '#536b9f'],
  };
  const [fill, stroke] = colors[node.type] || colors.evidence;
  const age = Math.min(1, ((performance.now() - (node.createdAt || 0)) / 520) || 1);
  const eased = 1 - Math.pow(1 - age, 3);
  const drawRadius = Math.max(2, radius * (0.72 + eased * 0.28));
  ctx.save();
  ctx.globalAlpha = 0.45 + eased * 0.55;
  ctx.beginPath();
  ctx.arc(node.x, node.y, drawRadius, 0, 2 * Math.PI, false);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.lineWidth = node.type === 'claim' ? 2.2 : 1.5;
  ctx.strokeStyle = stroke;
  ctx.stroke();
  ctx.restore();
  const fontSize = Math.max(8, 12 / globalScale);
  if (globalScale < 2.6 || node.type === 'claim') {
    drawGraphLabel(ctx, node, node.x, node.y + radius + fontSize + 2, fontSize);
  }
}

function drawGraphLabel(ctx, node, x, y, fontSize) {
  const label = String(node.label || '').slice(0, 18);
  ctx.save();
  ctx.fillStyle = '#0f3650';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = `800 ${fontSize}px Inter, system-ui`;
  ctx.fillText(label, x, y);
  ctx.restore();
}

function parseGraphLabel(label) {
  const match = String(label || '').match(/^(.+)\^(.*?)_(.*)$/);
  if (!match) return { base: String(label || '').slice(0, 18), sup: '', sub: '' };
  return { base: match[1], sup: match[2], sub: match[3] };
}


function mergeJobProgress(job, patch) {
  const nextProgress = patch.progress == null ? job.progress : Math.max(job.progress || 0, patch.progress);
  const nextToolCalls = patch.toolCalls == null ? job.toolCalls : Math.max(job.toolCalls || 0, patch.toolCalls);
  const nextTokens = patch.tokens == null ? job.tokens : Math.max(job.tokens || 0, patch.tokens);
  return { ...job, ...patch, progress: nextProgress, toolCalls: nextToolCalls, tokens: nextTokens };
}

function handleStreamEvent(data, localJobId, claim, setJobs, setActivity) {
  if (data.statistics) {
    setJobs(current => current.map(job => job.id === localJobId &&
      (!job.statistics || data.statistics.elapsed_ms >= job.statistics.elapsed_ms)
      ? { ...job, statistics: data.statistics }
      : job));
  }
  if (data.type === 'statistics') return;
  if (data.type === 'progress') {
    setJobs((current) => current.map((job) => job.id === localJobId ? mergeJobProgress(job, {
      phase: data.phase || job.phase,
      progress: Number(data.progress ?? job.progress ?? 5),
      progressNote: data.message || data.progressNote || job.progressNote,
      tokens: data.token_usage?.total_tokens ?? job.tokens,
    }) : job));
    if (data.message) setActivity(data.message);
    return;
  }
  if (data.type === 'claim_node') {
    setJobs((current) => current.map((job) => job.id === localJobId ? mergeJobProgress(job, { claimTree: upsertClaimTreeNode(job.claimTree, streamClaimNodeToTree(data, claim)), streamGraph: appendClaimNodeToStreamGraph(job.streamGraph, data, claim), progress: Math.max(job.progress || 5, 5), progressNote: tt('stream.understandingClaim') }) : job));
    return;
  }
  if (data.type === 'claim_decomposed') {
    setJobs((current) => current.map((job) => {
      if (job.id !== localJobId) return job;
      const parent = streamClaimNodeToTree(data.parent_node || { node_id: data.node_id, text: claim }, claim);
      const children = (data.children || []).map((item) => streamClaimNodeToTree(item, claim));
      return mergeJobProgress(job, { claimTree: upsertClaimTreeChildren(job.claimTree, parent, children), streamGraph: appendClaimDecompositionToStreamGraph(job.streamGraph, parent, children, data), progress: Math.max(job.progress || 5, 5), progressNote: tt('stream.splitSubclaims', { count: children.length }) });
    }));
    return;
  }
  if (data.type === 'search_step') {
    const note = tt('stream.searching', { tool: data.tool || tt('common.source'), query: data.query || claim });
    setJobs((current) => current.map((job) => {
      if (job.id !== localJobId) return job;
      const stepIndex = Number(data.step_index || 0);
      return mergeJobProgress(job, { phase: 'retrieving', progressNote: note, toolCalls: Math.max(job.toolCalls || 0, stepIndex, (job.toolCalls || 0) + 1), tokens: data.token_usage?.total_tokens ?? job.tokens, searchEvents: [...(job.searchEvents || []), data], documents: mergeById(job.documents || [], data.documents || [], 'document_id') });
    }));
    return;
  }
  if (data.type === 'evidence') {
    const evidence = eventEvidenceToCard(data);
    const note = tt('stream.confirmedEvidence', { relation: labelText(data.relation || 'relevant'), title: evidence.title || evidence.url || tt('verify.untitledEvidence') });
    setJobs((current) => current.map((job) => {
      if (job.id !== localJobId) return job;
      return mergeJobProgress(job, { phase: 'analyzing', progressNote: note, tokens: data.token_usage?.total_tokens ?? job.tokens, evidence: mergeById(job.evidence || [], [evidence], 'id'), streamGraph: appendStreamGraph(job.streamGraph, claim, data) });
    }));
    return;
  }
  if (data.type === 'aggregation') {
    setJobs((current) => current.map((job) => {
      if (job.id !== localJobId) return job;
      return mergeJobProgress(job, { phase: 'finalizing', progressNote: tt('phase.finalizing'), draftVerdict: data.verdict || job.draftVerdict, confidence: Number(data.confidence ?? job.confidence ?? 0), summary: data.summary ?? job.summary, tokens: data.token_usage?.total_tokens ?? job.tokens });
    }));
    return;
  }
  if (data.type === 'result') {
    const result = normalizeVerifyResult(data.result);
    setJobs((current) => current.map((job) => job.id === localJobId ? mergeJobProgress(job, { ...result, evidence: result.evidence, rawResult: data.result, graph: data.result?.graph || job.graph, claimTree: result.claimTree || job.claimTree || claimTreeFromGraph(data.result?.graph), streamGraph: null, status: 'done', phase: 'done', progress: 100, progressNote: tt('verify.complete') }) : job));
    return;
  }
  if (data.type === 'rejected') {
    setJobs((current) => current.map(job => job.id === localJobId ? {
      ...job, status: 'rejected', phase: 'done', progress: 100, progressNote: data.reason, summary: data.reason,
    } : job));
    return;
  }
  if (data.type === 'interrupted' || data.type === 'error') {
    setJobs((current) => current.map((job) => job.id === localJobId ? mergeJobProgress(job, { status: data.type === 'interrupted' ? 'interrupted' : 'failed', phase: 'finalizing', progress: 100, progressNote: data.error || tt('verify.failed'), summary: data.error || job.summary }) : job));
    return;
  }
  if (data.type === 'cancelled') {
    setJobs((current) => current.map((job) => job.id === localJobId ? mergeJobProgress(job, { status: 'cancelled', phase: 'finalizing', progress: 100, progressNote: data.message || tt('verify.cancelled'), summary: data.message || job.summary }) : job));
    return;
  }
  if (data.message) {
    setJobs((current) => current.map((job) => {
      if (job.id !== localJobId || job.status === 'done' || job.status === 'cancelled') return job;
      return mergeJobProgress(job, {
        phase: statusToPhase(data.status) || job.phase,
        progress: Number(data.progress ?? job.progress ?? 5),
        progressNote: data.message,
        tokens: data.token_usage?.total_tokens ?? job.tokens,
      });
    }));
    setActivity(data.message);
  }
}
function streamClaimNodeToTree(data, fallbackText) {
  const claim = data.claim || {};
  return {
    node_id: data.node_id,
    parent_node_id: data.parent_node_id || null,
    claim_id: data.claim_id || claim.claim_id || data.node_id,
    text: data.text || claim.text || fallbackText,
    span: data.span || claim.span || null,
    dimension: data.dimension || claim.dimension || 'none',
    parent_relation: data.parent_relation || claim.metadata?.parent_relation || 'supports',
    depth: Number(data.depth || 0),
    state: data.state || {},
    children: data.children || [],
  };
}

function upsertClaimTreeNode(tree, node) {
  if (!node?.node_id) return tree;
  if (!tree || tree.node_id === node.node_id || !node.parent_node_id) return { ...node, children: tree?.children || node.children || [] };
  return upsertClaimTreeChildren(tree, { node_id: node.parent_node_id }, [node]);
}

function upsertClaimTreeChildren(tree, parent, children) {
  if (!tree) return { ...parent, children };
  if (tree.node_id === parent.node_id) {
    return { ...tree, ...parent, children: mergeTreeChildren(tree.children || [], children) };
  }
  return { ...tree, children: (tree.children || []).map((child) => upsertClaimTreeChildren(child, parent, children)) };
}

function mergeTreeChildren(existing, incoming) {
  const byId = new Map((existing || []).map((item) => [item.node_id, item]));
  incoming.forEach((item) => {
    const previous = byId.get(item.node_id);
    byId.set(item.node_id, previous ? { ...previous, ...item, children: previous.children || item.children || [] } : item);
  });
  return Array.from(byId.values());
}

function claimTreeFromGraph(graph) {
  const nodes = Array.isArray(graph?.nodes) ? graph.nodes : [];
  const edges = Array.isArray(graph?.edges) ? graph.edges : [];
  const claimNodes = nodes.filter((node) => String(node.node_type || node.type || '').toLowerCase().includes('claim'));
  if (!claimNodes.length) return null;
  const byId = new Map(claimNodes.map((node) => [String(node.node_id || node.id), graphClaimNodeToTree(node)]));
  const childTargets = new Set();
  edges.forEach((edge) => {
    const relation = String(edge.relation || edge.type || '').toLowerCase();
    if (relation !== 'child') return;
    const source = String(edge.source_node_id || edge.source || '');
    const target = String(edge.target_node_id || edge.target || '');
    const parent = byId.get(source);
    const child = byId.get(target);
    if (parent && child) {
      childTargets.add(target);
      parent.children = mergeTreeChildren(parent.children || [], [{ ...child, parent_relation: edge.metadata?.parent_relation || child.parent_relation }]);
    }
  });
  const rootId = graph?.metadata?.root_claim_id ? `claim:${graph.metadata.root_claim_id}` : null;
  return byId.get(rootId) || Array.from(byId.entries()).find(([id]) => !childTargets.has(id))?.[1] || byId.values().next().value;
}

function graphClaimNodeToTree(node) {
  const claim = node.claim || {};
  return {
    node_id: node.node_id || node.id,
    claim_id: claim.claim_id || node.node_id || node.id,
    text: claim.text || node.text || '',
    span: claim.span || null,
    dimension: claim.dimension || 'none',
    parent_relation: claim.metadata?.parent_relation || 'supports',
    depth: Number(node.state?.depth || 0),
    state: node.state || {},
    children: [],
  };
}

function eventEvidenceToCard(data) {
  const evidence = data.evidence || {};
  return {
    id: evidence.evidence_id || data.evidence_node_id,
    title: evidence.title || evidence.source_name || tt('common.evidence'),
    url: evidence.url || '',
    source_name: evidence.source_name || '',
    source_type: evidence.source_type || '',
    credibility: evidence.credibility ?? data.credibility_score,
    stance: data.relation || 'neutral',
    summary: evidence.summary || (evidence.contents || []).join(' ').slice(0, 360),
    text: evidence.text || (evidence.contents || []).join(' '),
    detail: evidence.detail || evidence.text || evidence.summary || '',
  };
}

function appendClaimNodeToStreamGraph(graph, data, fallbackText) {
  const node = streamClaimNodeToTree(data, fallbackText);
  const next = graph ? { ...graph, nodes: [...(graph.nodes || [])], edges: [...(graph.edges || [])] } : { graph_id: data.claim_id || data.job_id || 'stream', nodes: [], edges: [] };
  upsertStreamClaimGraphNode(next, node);
  if (node.parent_node_id) {
    upsertStreamGraphEdge(next, {
      edge_id: `child:${node.parent_node_id}->${node.node_id}`,
      source_node_id: node.parent_node_id,
      target_node_id: node.node_id,
      relation: 'child',
      metadata: { parent_relation: node.parent_relation },
    });
  }
  return next;
}

function appendClaimDecompositionToStreamGraph(graph, parent, children, data = {}) {
  const next = graph ? { ...graph, nodes: [...(graph.nodes || [])], edges: [...(graph.edges || [])] } : { graph_id: data.claim_id || data.job_id || 'stream', nodes: [], edges: [] };
  upsertStreamClaimGraphNode(next, parent);
  children.forEach((child) => {
    upsertStreamClaimGraphNode(next, child);
    upsertStreamGraphEdge(next, {
      edge_id: `child:${parent.node_id}->${child.node_id}`,
      source_node_id: parent.node_id,
      target_node_id: child.node_id,
      relation: 'child',
      metadata: { parent_relation: child.parent_relation },
    });
  });
  return next;
}

function upsertStreamClaimGraphNode(graph, node) {
  if (!node?.node_id) return;
  const payload = {
    node_id: node.node_id,
    node_type: 'claim',
    claim: {
      claim_id: node.claim_id || node.node_id,
      text: node.text || '',
      span: node.span || null,
      dimension: node.dimension || 'none',
      metadata: { parent_relation: node.parent_relation || 'supports' },
    },
    state: node.state || {},
    evidence: null,
  };
  const index = graph.nodes.findIndex((item) => String(item.node_id || item.id) === String(node.node_id));
  if (index >= 0) graph.nodes[index] = { ...graph.nodes[index], ...payload, claim: { ...(graph.nodes[index].claim || {}), ...payload.claim } };
  else graph.nodes.push(payload);
}

function upsertStreamGraphEdge(graph, edge) {
  if (!edge?.source_node_id || !edge?.target_node_id) return;
  const edgeId = edge.edge_id || `${edge.relation || 'edge'}:${edge.source_node_id}->${edge.target_node_id}`;
  if (graph.edges.some((item) => String(item.edge_id || '') === String(edgeId))) return;
  graph.edges.push({ ...edge, edge_id: edgeId });
}

function appendStreamGraph(graph, claim, data) {
  const next = graph ? { ...graph, nodes: [...(graph.nodes || [])], edges: [...(graph.edges || [])] } : { graph_id: data.claim_id || data.job_id || 'stream', nodes: [], edges: [] };
  const claimNodeId = data.claim_node_id || 'claim:root';
  if (!next.nodes.some((node) => node.node_id === claimNodeId)) {
    next.nodes.push({ node_id: claimNodeId, node_type: 'claim', claim: { text: claim }, evidence: null });
  }
  if (!next.nodes.some((node) => node.node_id === data.evidence_node_id)) {
    next.nodes.push({ node_id: data.evidence_node_id, node_type: 'evidence', claim: null, evidence: data.evidence });
  }
  const edge = data.edge || { edge_id: data.edge_id, source_node_id: claimNodeId, target_node_id: data.evidence_node_id, relation: data.relation, metadata: { stance_score: data.stance_score, relevance_score: data.relevance_score, credibility_score: data.credibility_score } };
  upsertStreamGraphEdge(next, edge);
  return next;
}

function mergeById(existing, incoming, key) {
  const seen = new Set(existing.map((item) => item[key] || item.id || item.url || item.title));
  const merged = [...existing];
  incoming.forEach((item) => {
    const itemKey = item[key] || item.id || item.url || item.title;
    if (!seen.has(itemKey)) {
      seen.add(itemKey);
      merged.push(item);
    }
  });
  return merged;
}

function normalizeVerifyResult(payload) {
  return {
    claim: payload.claim,
    verdict: payload.verdict,
    confidence: payload.confidence,
    summary: payload.summary,
    evidence: payload.evidence,
    graph: payload.graph,
    aggregation: payload.aggregation,
    claimAggregations: payload.claim_aggregations,
    claimTree: payload.claim_tree,
    statistics: payload.statistics,
    tokens: payload.token_usage.total_tokens,
    toolCalls: payload.tool_calls,
  };
}
function useHeroCanvas(ref) { useEffect(() => { const canvas = ref.current; if (!canvas) return; let frame = 0; let raf = 0; const render = () => { drawHero(canvas, frame++); raf = requestAnimationFrame(render); }; render(); return () => cancelAnimationFrame(raf); }, [ref]); }
function drawHero(canvas, frame) { const dpr = window.devicePixelRatio || 1; const rect = canvas.getBoundingClientRect(); canvas.width = Math.max(900, Math.floor(rect.width * dpr)); canvas.height = Math.max(560, Math.floor(rect.height * dpr)); const ctx = canvas.getContext('2d'); ctx.scale(dpr, dpr); const width = canvas.width / dpr; const height = canvas.height / dpr; ctx.clearRect(0, 0, width, height); ctx.fillStyle = '#eef8ff'; ctx.fillRect(0, 0, width, height); const nodes = [[0.18,0.58,'#b9e6ff'],[0.36,0.35,'#d7f1ff'],[0.58,0.54,'#94d5ff'],[0.78,0.30,'#cceeff'],[0.84,0.70,'#8ecfff']]; ctx.strokeStyle = '#7cbde5'; ctx.lineWidth = 2; ctx.globalAlpha = 0.65; ctx.beginPath(); nodes.forEach((node, i) => { const [x,y]=node; const px=x*width; const py=y*height + Math.sin(frame/48+i)*8; if(i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py); }); ctx.stroke(); ctx.globalAlpha = 1; nodes.forEach((node,i)=>{ const [x,y,color]=node; const px=x*width; const py=y*height + Math.sin(frame/48+i)*8; ctx.fillStyle=color; ctx.beginPath(); ctx.arc(px,py,30+i*3,0,Math.PI*2); ctx.fill(); ctx.strokeStyle='#155e8a'; ctx.lineWidth=2; ctx.stroke(); }); }
function displayJobBadge(job) {
  if (job.status === 'done') return { value: job.verdict || 'done', label: labelText(job.verdict || 'done') };
  if (job.status === 'rejected' || job.status === 'interrupted') return { value: 'failed', label: tt(`job.${job.status}`) };
  if (job.status === 'failed') return { value: 'failed', label: tt('job.failed') };
  if (job.status === 'cancelled') return { value: 'cancelled', label: tt('job.stopped') };
  if (job.phase === 'finalizing') return { value: 'running', label: tt('job.finalizing') };
  return { value: 'running', label: tt('job.verifying') };
}
function verdictClass(label) { const text = String(label || 'pending'); if (text === 'uncertain') return 'uncertain'; if (text.includes('false')) return 'false'; if (text.includes('true') && text !== 'half_true') return 'true'; if (text === 'failed') return 'false'; if (text === 'cancelled') return 'pending'; if (text === 'pending' || text === 'running' || text === 'queued' || text === 'done') return 'pending'; return 'mixed'; }
function labelText(label) {
  const value = String(label || 'pending').toLowerCase();
  const exact = tt(`label.${value}`);
  if (exact !== `label.${value}`) return exact;
  return value.replace(/_/g, ' ').toUpperCase();
}

const HISTORY_KEY = 'truthtrace.verification-history';
const LANGUAGE_KEY = 'truthtrace.language';

function loadHistory() {
  try {
    return JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]');
  } catch {
    return [];
  }
}

function saveHistory(records) {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(records));
  } catch {
    if (records.length > 1) saveHistory(records.slice(0, Math.floor(records.length / 2)));
  }
}

function exportResult(job) {
  const blob = new Blob([JSON.stringify(job.rawResult, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `truthtrace-${job.serverJobId || job.id}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function api(path, body) {
  const response = await fetch(`/api${path}`, body === undefined ? {} : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-User-Timezone': Intl.DateTimeFormat().resolvedOptions().timeZone },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(formatApiError(data.detail) || tt('intent.failedWithStatus', { status: response.status }));
  return data;
}

function RunRoute({ run, history, liveProps, onRestore, onRecover, onRetry, onSendDiscussion, busy }) {
  const { runId } = useParams();
  const record = history.find(item => item.id === runId);
  const isLive = run?.id === runId;
  const pending = record?.jobs.some(job => job.serverJobId && !TERMINAL_JOB_STATUSES.has(job.status));
  useEffect(() => {
    if (!isLive && !busy && pending) onRecover(record);
  }, [runId, isLive, busy, pending]);
  if (isLive) return <VerifyPage key={runId} {...liveProps} />;
  if (!record) return <Navigate to="/verify" replace />;
  return <VerifyPage key={runId} originalClaim={record.input} jobs={record.jobs} candidates={record.candidates} intentStatistics={record.intentStatistics}
    selected={new Set(record.selectedIds)} selectedCount={record.selectedIds.length} workflowStep="idle"
    discussion={record.discussion} setDiscussion={update => onRestore(record, update)}
    retryJob={busy ? undefined : job => onRetry(job, record)}
    onSendDiscussion={message => onSendDiscussion(record, message)} />;
}

function TruthTraceShell() {
  const navigate = useNavigate();
  const [language, setLanguageState] = useState(() => normalizeLanguage(localStorage.getItem(LANGUAGE_KEY) || getInitialLanguage()));
  const [run, setRun] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [selected, setSelected] = useState(new Set());
  const [jobs, setJobs] = useState([]);
  const [workflowStep, setWorkflowStep] = useState('idle');
  const [activity, setActivity] = useState('');
  const [discussion, setDiscussion] = useState(() => initialDiscussionState());
  const [history, setHistory] = useState(loadHistory);
  const [toast, setToast] = useState(null);
  const toastTimer = useRef(null);
  const streams = useRef(new Set());
  activeLanguage = language;
  const t = (key, params) => translate(language, key, params);
  const setLanguage = value => {
    localStorage.setItem(LANGUAGE_KEY, value);
    setLanguageState(value);
  };
  const busy = workflowStep === 'analyzing' || workflowStep === 'running';

  useEffect(() => () => {
    clearTimeout(toastTimer.current);
    streams.current.forEach(source => source.close());
  }, []);

  useEffect(() => {
    saveHistory(history);
  }, [history]);

  useEffect(() => {
    if (!run || !jobs.length || !(jobs.some(job => job.serverJobId) || jobs.every(job => TERMINAL_JOB_STATUSES.has(job.status)))) return;
    const firstResult = jobs.find(job => job.status === 'done') || jobs[0];
    const record = {
      ...run, candidates, selectedIds: [...selected], verdict: firstResult.verdict === 'pending' ? firstResult.status : firstResult.verdict,
      updatedAt: new Date().toISOString(),
      jobs: jobs.map(job => TERMINAL_JOB_STATUSES.has(job.status) ? job : { ...job, streamGraph: null, documents: [], searchEvents: [] }),
      discussion: { ...discussion, busy: false, input: '' },
    };
    setHistory(previous => [record, ...previous.filter(item => item.id !== run.id)].slice(0, 20));
  }, [run, busy, jobs, candidates, selected, discussion.messages, discussion.placeholder]);

  useEffect(() => {
    if (workflowStep !== 'idle' || !run || discussion.runKey === run.id) return;
    const ids = completedIds(jobs);
    if (!ids.length) return;
    setDiscussion(current => ({ ...current, runKey: run.id, busy: true, placeholder: t('verify.generating') }));
    api('/discussion', { job_ids: ids, mode: 'initial_summary', response_language: discussionLanguageForJobs(jobs) })
      .then(({ answer }) => setDiscussion(current => current.runKey === run.id
        ? { ...current, busy: false, placeholder: '', messages: [{ role: 'assistant', content: answer }] }
        : current))
      .catch(error => setDiscussion(current => current.runKey === run.id
        ? { ...current, busy: false, error: error.message, placeholder: t('discussion.failedPlaceholder') }
        : current));
  }, [workflowStep, run, jobs, discussion.runKey]);

  function showToast(message, type) {
    clearTimeout(toastTimer.current);
    setToast({ message, type });
    toastTimer.current = setTimeout(() => setToast(null), 3600);
  }

  function patchJob(id, patch) {
    setJobs(previous => previous.map(job => job.id === id ? mergeJobProgress(job, patch) : job));
  }

  function failJob(id, message, serverId) {
    setActivity(message);
    patchJob(id, { status: 'failed', canRetry: Boolean(serverId), phase: 'finalizing', progress: 100, progressNote: message, summary: message });
  }

  function applyServerJob(pending, job) {
    const checkpointGraph = job.checkpoint_graph;
    patchJob(pending.id, {
      serverJobId: job.job_id, canRetry: job.can_retry, checkpointStage: job.checkpoint_stage,
      statistics: job.result?.statistics ?? pending.statistics ?? job.checkpoint_statistics,
      ...(checkpointGraph ? { streamGraph: checkpointGraph, claimTree: claimTreeFromGraph(checkpointGraph) } : {}),
    });
    const event = {
      done: { type: 'result', result: job.result },
      rejected: { type: 'rejected', reason: job.result?.reason },
      cancelled: { type: 'cancelled' },
      interrupted: { type: 'interrupted', error: job.error },
      failed: { type: 'error', error: job.error },
    }[job.status];
    if (event) handleStreamEvent(event, pending.id, pending.claim, setJobs, setActivity);
  }

  async function streamJob(pending, initialJob = null) {
    let serverId = initialJob?.job_id;
    try {
      const job = initialJob || await api('/verify', { claim: pending.claim, background: true });
      serverId = job.job_id;
      patchJob(pending.id, { status: job.status });
      applyServerJob(pending, job);
      if (TERMINAL_JOB_STATUSES.has(job.status)) return;
      await new Promise((resolve, reject) => {
        const source = new EventSource(`/api/jobs/${serverId}/events?attempt=${job.attempt}`);
        streams.current.add(source);
        const close = () => {
          source.close();
          streams.current.delete(source);
        };
        async function refresh() {
          const current = await api(`/jobs/${serverId}`);
          if (current.attempt !== job.attempt) {
            close();
            await streamJob(pending, current);
            resolve();
          } else if (TERMINAL_JOB_STATUSES.has(current.status)) {
            close();
            applyServerJob(pending, current);
            resolve();
          }
        }
        function syncTerminal() {
          refresh().catch(error => { close(); reject(error); });
        }
        source.onmessage = message => {
          const { type, data } = JSON.parse(message.data);
          if (type === 'finished') {
            close();
            syncTerminal();
          } else {
            patchJob(pending.id, { status: 'running' });
            handleStreamEvent({ ...data, type }, pending.id, pending.claim, setJobs, setActivity);
          }
        };
        source.onerror = syncTerminal;
      });
    } catch (error) {
      failJob(pending.id, error.message, serverId);
    }
  }

  function restoreRecord(record) {
    setRun({ id: record.id, input: record.input, intentStatistics: record.intentStatistics });
    setCandidates(record.candidates);
    setSelected(new Set(record.selectedIds));
    setJobs(record.jobs);
    setDiscussion(record.discussion);
    setActivity('');
  }

  async function recoverRun(record) {
    restoreRecord(record);
    setWorkflowStep('running');
    await Promise.all(record.jobs.filter(job => job.serverJobId && !TERMINAL_JOB_STATUSES.has(job.status)).map(async job => {
      try {
        await streamJob(job, await api(`/jobs/${job.serverJobId}`));
      } catch (error) {
        failJob(job.id, error.message, job.serverJobId);
      }
    }));
    setWorkflowStep('idle');
  }

  async function retryJob(job, record = null) {
    if (busy) return;
    if (record) restoreRecord(record);
    setWorkflowStep('running');
    setDiscussion(initialDiscussionState(t('verify.waitForConclusion')));
    try {
      const current = await api(`/jobs/${job.serverJobId}`);
      const next = current.can_retry ? await api(`/verify/${job.serverJobId}/retry`, {}) : current;
      setJobs(previous => previous.map(item => item.id === job.id ? {
        ...item, status: next.status, canRetry: false, progress: 4, statistics: next.checkpoint_statistics,
        progressNote: t(next.checkpoint_stage ? 'job.resume' : 'job.retry'),
      } : item));
      await streamJob({ ...job, statistics: next.checkpoint_statistics }, next);
    } catch (error) {
      failJob(job.id, error.message, job.serverJobId);
    } finally {
      setWorkflowStep('idle');
    }
  }

  async function verifyClaims(claims) {
    if (!claims.length) return;
    setWorkflowStep('running');
    setActivity(t('verify.startingRetrieval'));
    const pending = claims.map((item, index) => ({
      id: item.id, rootIndex: index, claim: item.claim, sourceInput: item.sourceInput,
      status: 'queued', verdict: 'pending', confidence: 0, progress: 4,
      phase: 'preparing', progressNote: t('verify.preparePlan'), summary: t('verify.inProgress'),
      toolCalls: 0, tokens: 0, evidence: [], claimTree: null,
    }));
    setJobs(pending);
    await Promise.all(pending.map(job => streamJob(job)));
    setWorkflowStep('idle');
  }

  async function startVerification(text) {
    if (busy) return;
    const id = createRunId();
    setRun({ id, input: text });
    setCandidates([]);
    setSelected(new Set());
    setJobs([]);
    setDiscussion(initialDiscussionState(t('verify.waitForConclusion')));
    setWorkflowStep('analyzing');
    setActivity(t('verify.analyzingIntent'));
    navigate(`/verify/run/${id}`);
    try {
      const result = await api('/intent', { input: text });
      setRun(current => current.id === id ? { ...current, intentStatistics: result.statistics } : current);
      const claims = result.claims.map((item, index) => ({ ...item, id: `c${index + 1}`, sourceInput: text }));
      if (result.warning) showToast(result.warning, 'warning');
      if (result.verifiable === false || !claims.length) {
        setActivity(result.reason || t('verify.noConcreteClaim'));
        setWorkflowStep('invalid');
        return;
      }
      setCandidates(claims);
      setSelected(new Set(claims.map(claim => claim.id)));
      if (result.needs_selection || claims.length > 1) {
        setWorkflowStep('select');
        setActivity(t('verify.multipleClaims'));
      } else {
        await verifyClaims(claims);
      }
    } catch (error) {
      setActivity(error.message);
      setWorkflowStep('invalid');
      showToast(error.message, 'error');
    }
  }

  function toggleCandidate(id) {
    setSelected(previous => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function cancelJob(job) {
    try {
      await api(`/verify/${job.serverJobId}/cancel`, {});
    } catch (error) {
      showToast(error.message, 'error');
    }
  }

  function updateStoredDiscussion(record, update) {
    setHistory(previous => previous.map(item => item.id === record.id ? { ...item, discussion: update(item.discussion) } : item));
  }

  async function sendDiscussion(activeJobs, activeDiscussion, update, message) {
    const text = message.trim();
    if (!text || activeDiscussion.busy) return;
    const ids = completedIds(activeJobs);
    const previous = activeDiscussion.messages;
    const messages = [...previous, { role: 'user', content: text }];
    update(current => ({ ...current, messages, input: '', error: '', busy: true }));
    try {
      const answer = ids.length ? await api('/discussion', {
        job_ids: ids, message: text, history: previous,
        response_language: discussionLanguageForText(text),
      }) : null;
      if (!answer) throw new Error(t('verify.noDiscussionResults'));
      update(current => ({ ...current, busy: false, messages: [...messages, { role: 'assistant', content: answer.answer }] }));
    } catch (error) {
      update(current => ({ ...current, busy: false, error: error.message }));
    }
  }

  function hideRun(record) {
    setHistory(previous => previous.filter(item => item.id !== record.id));
  }

  const liveProps = {
    originalClaim: run?.input, intentStatistics: run?.intentStatistics, candidates, selected, selectedCount: selected.size, toggleCandidate,
    jobs, workflowStep, activity, discussion, setDiscussion, cancelJob, retryJob,
    verifySelected: () => verifyClaims(candidates.filter(item => selected.has(item.id))),
    onSendDiscussion: message => sendDiscussion(jobs, discussion, update =>
      setDiscussion(current => current.runKey === run.id ? update(current) : current), message),
  };
  return (
    <I18nContext.Provider value={{ language, setLanguage, t }}>
      <div className="app-shell" lang={language === 'zh' ? 'zh-CN' : 'en'}>
        <AppTopbar />
        <Toast toast={toast} onDismiss={() => setToast(null)} />
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/settings" element={<SettingsPage request={api} t={t} />} />
          <Route path="/verify" element={<VerificationHomePage startVerification={startVerification}
            history={history} workflowStep={workflowStep} onHideHistoryRecord={hideRun}
            onRestoreRun={record => navigate(`/verify/run/${record.id}`)} />} />
          <Route path="/verify/run/:runId" element={<RunRoute run={run} history={history} liveProps={liveProps}
            onRestore={updateStoredDiscussion} onRecover={recoverRun} onRetry={retryJob} busy={busy}
            onSendDiscussion={(record, message) => sendDiscussion(record.jobs, record.discussion, update => updateStoredDiscussion(record, update), message)} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <AppFooter />
      </div>
    </I18nContext.Provider>
  );
}

function completedIds(jobs) {
  return jobs.filter(job => job.status === 'done').map(job => job.serverJobId);
}

createRoot(document.getElementById('root')).render(<App />);
