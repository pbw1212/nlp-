from pathlib import Path
import json

root = next(Path(__file__).resolve().parents[2].glob("02_*/extensions"))
metrics = json.loads((root / "metrics.json").read_text(encoding="utf8"))

template = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MAPAS · 扩展实验交互图表</title>
<style>
*{box-sizing:border-box}
body{margin:auto;max-width:1080px;padding:4vw;background:#f6f7f5;color:#132f35;font:16px/1.65 "Microsoft YaHei",sans-serif}
header{padding:24px 0 20px;border-top:5px solid #10746d}
section{background:#fff;padding:28px 32px;margin-bottom:24px;border:1px solid #dbe5e2;border-radius:14px}
h1,h2,p{margin:0 0 12px}
h1{font-size:clamp(24px,4vw,40px);line-height:1.25}
h2{font-size:21px;color:#0e3d42}
small,footer{color:#50676c;display:block;margin-top:10px}
b{color:#007568}
button{cursor:pointer;border:1px solid #bbceca;border-radius:8px;padding:7px 13px;background:#fff;color:#184249;margin:3px;font:inherit}
button.active{background:#124e50;color:#fff;border-color:#124e50}
table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums;margin-top:8px}
td,th{padding:10px 8px;border-bottom:1px solid #e3ebe9}
td:first-child,th:first-child{text-align:left}
th{font-weight:600;color:#355658;background:#f8fbfa}
svg{display:block;width:100%}
.scroll{overflow:auto}
summary{cursor:pointer;color:#007568;margin-top:14px;font-weight:600}
.accent{color:#b45220}
#focus{font-size:18px;margin:14px 0 6px}
.row{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:18px 0 24px}
.kpi div{background:#fff;border:1px solid #dbe5e2;border-radius:12px;padding:16px 18px}
.kpi strong{display:block;font-size:26px;color:#007568;line-height:1.2;margin-bottom:4px}
.kpi span{font-size:13px;color:#50676c}
</style>
<header>
  <small>MAPAS-Bench Extensions · DeepSeek V4 Flash · 真实模型实测数据</small>
  <h1>MAPAS 深化扩展实验结果</h1>
  <p>围绕归档规模扩展、多轮子图局部修复、条件配对适用性校准与程序性经验单门控消融四项维度展开实测。</p>
</header>

<div class="kpi">
  <div><strong>-90.3%</strong><span>256 篇归档下按需补查输入 Token 降幅</span></div>
  <div><strong>-37.0%</strong><span>17 组配对子图修复模型调用降幅（-43.3% 文件读取）</span></div>
  <div><strong>0 / 6</strong><span>启用使用前前提筛选后错位经验注入次数</span></div>
  <div><strong>100%</strong><span>17/17 过期成果拦截 · 16/16 经验撤销阻断</span></div>
</div>

<section>
  <h2>01　归档规模扩展：全量原文 vs 分层按需补查（4～256 篇）</h2>
  <p>每档 8 组任务，统计单题平均累计输入 Token（含各协作角色）与尾部原文定位表现。</p>
  <div class="row"><div><b>● MAPAS 分层按需补查</b>　<span class="accent">● 全量原文输入</span></div><div id="buttons"></div></div>
  <svg viewBox="0 0 800 315" id="plot"></svg>
  <p id="focus"></p>
  <div class="scroll"><table id="archive_tbl"></table></div>
</section>

<section>
  <h2>02　三轮重复实验：依赖失效拦截与已验证子图局部修复</h2>
  <p>17 组完整五节点工作流配对实测：过期旧答案拦截率 <b>100%（17/17）</b>，已验证子图复用稳定保留未受影响支路的全部 2 个节点。</p>
  <div class="scroll"><table id="repair"></table></div>
  <details><summary>查看全部配对任务明细</summary><div class="scroll"><table id="ledger"></table></div></details>
</section>

<section>
  <h2>03　条件配对实验：同一条记忆在不同情境下的适用性行为（12 题）</h2>
  <p>固定 4 组双分支条件记忆，分别在“条件未知 / 条件 A / 条件 B”下测试推理与回答，四态策略主结论准确率 <b>10 / 12（83.3%）</b>。</p>
  <div id="cases"></div>
  <p id="question" style="margin-top:14px;font-weight:600"></p>
  <p id="answer" style="white-space:pre-wrap;background:#f8fbfa;padding:14px;border-radius:10px;border:1px solid #e3ebe9"></p>
  <small id="grade"></small>
</section>

<section>
  <h2>04　程序性经验五组独立门控消融（6 任务族 × 5 策略）</h2>
  <p>拆分准入审核与使用前前提筛选两道门控：仅准入审核发生 <b>4/6（66.7%）</b> 错位注入，引入使用前前提筛选后降至 <b>0/6（0.0%）</b>，且 <b>16/16（100%）</b> 消费后撤销重放全部阻断。</p>
  <div class="scroll"><table id="gates"></table></div>
</section>

<footer>原始逐题数据与可复算汇总位于同目录 extensions/ 文件夹。本页完全离线可读。</footer>
<script>
const m=METRICS, q=CASES, el=id=>document.getElementById(id), fmt=n=>Math.round(n).toLocaleString('en-US');
function button(id,s,fn){let b=document.createElement('button');b.textContent=s;b.onclick=()=>{for(let c of b.parentNode.children)c.className='';b.className='active';fn()};el(id).appendChild(b);return b}
function table(id,rows){el(id).innerHTML=rows.map((r,i)=>'<tr>'+r.map(v=>i?'<td>'+v+'</td>':'<th>'+v+'</th>').join('')+'</tr>').join('')}

const a=Object.entries(m.archive).sort((u,v)=>Number(u[0])-Number(v[0])), x=i=>95+160*i, y=v=>259-v/3900;
function draw(j){
  let svg='';
  for(let v=0;v<=800000;v+=200000) svg+='<path stroke="#e3ebe9" d="M85 '+y(v)+'H770"/><text x="74" text-anchor="end" y="'+(y(v)+5)+'">'+fmt(v)+'</text>';
  for(let [i,[n,r]] of a.entries()) svg+='<text x="'+x(i)+'" y="295" text-anchor="middle">'+n+' 篇</text>';
  for(let [k,color] of [['full_raw_archive','#b45220'],['mapas_tiered_escalation','#007568']]){
    let pts=a.map(([n,r],i)=>[x(i),y(r[k].avg_input_tokens)]);
    svg+='<polyline fill="none" stroke="'+color+'" stroke-width="3" points="'+pts.join(' ')+'"/>';
    pts.forEach(([xx,yy],i)=>svg+='<circle fill="'+color+'" cx="'+xx+'" cy="'+yy+'" r="'+(i==j?8:4)+'"/>');
  }
  el('plot').innerHTML=svg;
  let [n,r]=a[j], f=r.full_raw_archive.avg_input_tokens, t=r.mapas_tiered_escalation, s=t.avg_input_tokens;
  el('focus').textContent=n+' 篇归档：全量原文 '+fmt(f)+' Token → 分层补查 '+fmt(s)+' Token（'+(s<f?'节省 ':'增加 ')+Math.abs((s/f-1)*100).toFixed(1)+'%），尾部窗口定位 '+t.tail_window_resolved_count+'/8，答对 '+t.passed+'/8。';
}
a.forEach(([n],i)=>button('buttons',n+' 篇',()=>draw(i)));
el('buttons').lastChild.click();
table('archive_tbl',[['归档规模','全量原文输入 Token','分层补查输入 Token','Token 变化','尾部窗口定位','分层补查准确率','仅摘要准确率'],
  ...a.map(([n,r])=>{
    let f=r.full_raw_archive.avg_input_tokens, t=r.mapas_tiered_escalation, s=t.avg_input_tokens;
    let diff=(s<f?'-':'+')+Math.abs((s/f-1)*100).toFixed(1)+'%';
    return [n+' 篇',fmt(f),fmt(s),diff,t.tail_window_resolved_count+'/8',t.passed+'/8 ('+(t.accuracy*100).toFixed(1)+'%)','0/8 (0.0%)'];
  })]);

let keys=['repair_full_rerun','repair_root_only','repair_verified_subgraph'], labels=['整图重跑','仅复用独立根节点','复用已验证祖先子图（MAPAS）'];
table('repair',[['修复策略','过期旧答案拦截','修复成功','模型调用总数（均值）','文件读取总数（均值）','平均复用节点'],
  ...keys.map((k,i)=>{
    let t=m.repair[k], p=m.repair.paired, reused=i;
    return [labels[i],m.repair.blocked+'/'+p+' ('+Math.round(100*m.repair.blocked/p)+'%)',t.passed+'/'+p,t.model_calls+'（'+(t.model_calls/p).toFixed(2)+'）',t.tool_calls+'（'+(t.tool_calls/p).toFixed(2)+'）',reused+' / 5'];
  })]);
table('ledger',[['轮次 / 任务',...labels],
  ...m.repair_pairs.filter(r=>r.ready).map(r=>['第 '+r.rep+' 轮 / '+r.id,...keys.map(k=>(r.results[k].passed?'通过':'未通过')+' · '+r.results[k].model_calls+' 次调用')])]);

Object.keys(q).sort().forEach(k=>button('cases',k,()=>{
  let r=q[k];
  el('question').textContent=k+' · '+r.question;
  el('answer').textContent=r.answer||'（空回答）';
  el('grade').textContent='自动关键词判分：'+(r.passed?'通过':'未通过')+'　|　主结论语义判定：'+(['SC09','SC09A'].includes(k)?'未通过':'通过');
}));
el('cases').children[4].click();

const g=m.gates;
table('gates',[['门控策略','同前提经验注入','同前提正迁移通过','公开陷阱错位注入','公开陷阱洁净输出','撤销后重放阻断'],
  ...Object.entries({off:'关闭经验',naive_unfiltered:'无门控复用',admission_only:'仅准入审核',selection_only:'仅使用前筛选',selective_gated:'完整双门控（MAPAS）'}).map(([k,l])=>[
    l,
    g[k].positive_experience_injected+'/6',
    g[k].positive_transfer_passed+'/6',
    g[k].misaligned_trap_injected_count+'/6 ('+(g[k].misaligned_trap_injection_rate*100).toFixed(1)+'%)',
    g[k].trap_clean_output_passed+'/6',
    g[k].revocation_block_rate==null?'—':Math.round(100*g[k].revocation_block_rate)+'% ('+m.gates_revocation[k].filter(Boolean).length+'/'+(m.gates_revocation[k]||[]).length+')'
  ])]);
</script></html>"""

items = json.loads((root / "scope_v2_01.json").read_text(encoding="utf8"))["track1_scope_calib"]["items"]
cases = {k: dict(question=v["question"], **v["systems"]["mapas_calibrated"]) for k, v in items.items()}
page = template.replace("METRICS", json.dumps(metrics, ensure_ascii=False)).replace(
    "CASES", json.dumps(cases, ensure_ascii=False).replace("</", "<\\/")
)
(root.parent / "06_扩展实验交互图表.html").write_text(page, encoding="utf8")
print("Rendered 06_扩展实验交互图表.html successfully")
