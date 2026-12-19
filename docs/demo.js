'use strict';
const $=id=>document.getElementById(id);
const e=(tag,t,p,cls)=>{let x=document.createElement(tag);if(t!==null)x.textContent=t;if(cls)x.className=cls;if(p)p.append(x);return x};
const pct=x=>x==null?'—':(100*x).toFixed(1)+'%';
const pp=x=>x==null?'—':(x>=0?'+':'')+(100*x).toFixed(1)+' pp';
let data;
function metric(p,label,value,detail){let m=e('div',null,p,'metric');e('div',label,m,'label');e('strong',value,m);e('small',detail,m)}
function table(parent,headers,rows){let t=e('table',null,parent),h=e('thead',null,t),tr=e('tr',null,h);headers.forEach(v=>e('th',v,tr));let b=e('tbody',null,t);for(let r of rows){let row=e('tr',null,b);for(let v of r)e('td',v,row)}}
function sample(report,aspect,branch){if(branch){let b=report.branches.find(x=>x.branch===branch);return b?{k:b.aspect_counts[aspect]||0,n:b.count,rate:b.aspects[aspect]||0}:null}let i=report.issues.find(i=>i.aspect===aspect),n=report.window_sizes[1],k=i?.recent_count||0;return {k,n,rate:k/n}}
function render(){
 let r=data[$('run').value],a=$('aspect').value,b=$('branch').value,issue=r.issues.find(i=>i.aspect===a);
 for(let id of ['metrics','issues','locations','evidence','outcome'])$(id).replaceChildren();
 metric($('metrics'),'Feedback analyzed',String(r.count),'Synthetic reviews');metric($('metrics'),'Complaint rate',pct(r.summary.recent_complaint_rate),'Recent owned reviews');metric($('metrics'),'Average rating',r.summary.recent_mean_rating.toFixed(2)+'/5','Recent window');metric($('metrics'),'Emerging alerts',String(r.summary.alerts),'Corrected significance test');
 table($('issues'),['Aspect','Priority','Recent rate','Change','Alert'],r.issues.map(i=>[i.aspect,i.priority.toFixed(1),pct(i.recent_rate),pp(i.delta),i.alert?'Emerging':'Monitor']));
 for(let loc of r.branches){let s=sample(r,a,loc.branch),d=e('div',null,$('locations'),'branch'),h=e('div',null,d,'branchline');e('span',loc.branch,h);e('span',pct(s.rate),h);let bar=e('div',null,e('div',null,d,'bartrack'),'barfill');bar.style.width=(100*s.rate)+'%';e('p',s.k+' / '+s.n+' reviews',d,'caption')}
 let evidence=(issue?.evidence||[]).filter(x=>!b||x.branch===b);if(!evidence.length)e('p','No displayed examples in this scope.',$('evidence'),'caption');for(let item of evidence.slice(0,6)){let d=e('div',null,$('evidence'),'evidence');e('b',item.id+' · '+item.branch,d);e('p',item.text,d);e('p','Matched clause: '+item.clause,d,'caption')}
 let pre=sample(data.baseline,a,b),post=sample(data.followup,a,b),out=$('outcome');if(pre&&post&&pre.n>=20&&post.n>=20){e('strong',pp(post.rate-pre.rate),out);e('p',pct(pre.rate)+' → '+pct(post.rate)+' · '+pre.k+'/'+pre.n+' → '+post.k+'/'+post.n,out);if(b){let peers=data.baseline.branches.filter(x=>x.branch!==b);let n=peers.reduce((s,x)=>s+x.count,0),change=0;for(let peer of peers){let pa=sample(data.baseline,a,peer.branch),pb=sample(data.followup,a,peer.branch);if(pa&&pb)change+=pa.n/n*(pb.rate-pa.rate)}e('h3','Peer-adjusted: '+pp(post.rate-pre.rate-change),out);e('p','Matched baseline-weighted peer locations. Descriptive, not causal.',out,'caption')}e('p','Suggested action: '+(data.baseline.issues.find(i=>i.aspect===a)?.action||'Review feedback manually.'),out)}else e('p','Insufficient comparable data.',out,'caption');
 $('status').textContent=r.windows.recent.join(' to ')+' · '+r.window_sizes[1]+' owned reviews';
}
async function init(){try{data=await(await fetch('sample-data.json')).json();for(let a of data.baseline.issues)e('option',a.aspect,$('aspect')).value=a.aspect;for(let b of data.baseline.branches)e('option',b.branch,$('branch')).value=b.branch;for(let [label,val,detail] of data.benchmarks)metric($('benchmarks'),label,val,detail);$('benchNote').textContent=data.note;render()}catch(err){$('status').textContent='Could not load sample data: '+err.message}}
for(let id of ['run','aspect','branch'])$(id).onchange=render;
$('download').onclick=()=>{if(!data)return;let u=URL.createObjectURL(new Blob([JSON.stringify(data[$('run').value],null,2)],{type:'application/json'}));let a=e('a',null);a.href=u;a.download='resolveiq-sample.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
init()
