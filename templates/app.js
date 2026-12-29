'use strict';
const el = id => document.getElementById(id);
const db = JSON.parse(el('catalog-data').textContent);
const stats = db.metrics;
const index = (rows, key) => Object.fromEntries(rows.map(r => [r[key], r]));
const studies = index(db.studies, 'polis_id');
const recordsByID = index(db.record_index || [],'polis_id');
const newReports = db.additional_publications || [];
const comparedReports = db.additional_comparison || [];
const phaseRows = db.phase_review || [];
const appraised = db.bias_review?.reports || [];
const byPMID = index(appraised,'pmid');
const viralSources = index(db.bias_review?.viral_load || [],'accession');
const targetOf = r => r.database==='PubMed'?byPMID[r.identifier]:undefined;
const forStudy = pid => appraised.filter(r=>r.study_ids.includes(pid));
const phasesByRecord = new Map(phaseRows.map(r=>[r.database+'|'+r.identifier,r]));
const phaseFor = (database,identifier) => phasesByRecord.get(database+'|'+identifier);
const selectedPhases = phaseRows.filter(r=>r.conservative==='yes');
const repeatByCase = index(db.repeat_review || [],'case_id');
const repeatGroup = r => repeatByCase[r.case_id]?.explicit_repeat==='yes'?'Explicit follow-up':'Other evidence';
const explicitPhases = selectedPhases.filter(r=>repeatGroup(r)==='Explicit follow-up');
const laterByKey = new Map((db.later_readings||[]).map(r=>[r.database+'|'+r.identifier,r]));
const laterFor = r => laterByKey.get(r.database+'|'+r.identifier);
const laterResult = r => {
  const v=laterFor(r);
  if(!v)return '';
  if(v.original_current!=='yes')return 'Earlier decision changed';
  if(v.supported==='yes' && v.current_lead!=='yes')return 'Review publication status';
  return v.current_lead==='yes'?'New evidence lead':'Still uncertain after rereading';
};
const laterDetails = r => {
  const v=laterFor(r);
  if(!v)return '';
  return sub(laterResult(r))+'<details><summary>Later evidence · '+e(v.case_id)+'</summary>'+
    external(v.later_source,v.later_material)+sub('Assignment · '+phaseDesign[v.result[0]])+
    sub('Repeated observations · '+phaseObserved[v.result[1]])+sub(phaseContribution[v.result[2]])+
    sub('AI readings · '+v.first+' and '+v.second+(v.adjudication?' · decision '+v.result:''))+
    sub('The original decision remains visible. This evidence alone cannot add a study.')+'</details>';
};
const defaultView = phaseRows.length?'phases':'shortlist';
const phaseGroup = r => r.conservative==='yes'?'Conservative set':
  r.conservative==='no'?'Main record set aside':r.main_status?'Earlier comparison only':'Outside main review';
const phaseDesign = {I:'Controlled infection',B:'Vaccination then infection',V:'Assigned vaccination',O:'Outside scope',U:'Unresolved'};
const phaseObserved = {Y:'Observed',N:'Ruled out',U:'Unclear',X:'Not established by design'};
const phaseContribution = {D:'Direct contribution',P:'No new contribution',U:'Unclear contribution'};
const phaseText = r => r.conservative==='yes'?'Conservative infection set':
  r.conservative==='no'?r.first_barrier:r.infection_support==='yes'?'Separate phase support':'No direct phase support';

const noComparison = comparedReports.filter(r=>r.comparison==='not comparable').length;
const reportsByID = index(newReports,'polis_id');
const needsReview = r => r.category==='main' && r.decision==='eligible' && r.main_status!=='include';
const reportGroup = r => r.polis_id?'Additional reports':'Earlier overlaps';
const reportTitle = r => r.pmid?'PMID '+r.pmid:'DOI '+r.doi;
const assessed = db.assessments || [];
const retained = assessed.filter(r=>r.retained_fields==='yes').length;
const confirmed = assessed.filter(r=>r.confirmed_fields==='yes').length;
const evidenceSet = r => r.confirmed_fields==='yes'?'Supported records':
  r.retained_fields==='yes'?'Set aside after confirmation':'Outside comparison';
const checkLabel = r => r.eligibility_check || 'No additional check';
const fieldSet = r => r.retained_fields==='yes'?'Retained fields':'Outside filtered set';
const activeInclusions = assessed.filter(r=>r.active==='yes' && r.outcome==='include').length;
const reviewerNote = db.human_readings?
  `AI agents reviewed the records. People contributed ${db.human_readings} reading(s).`:
  'AI agents are the reviewers. No person has checked their decisions.';
const recordsFor = pid => assessed.filter(x=>x.study_ids.includes(pid));
const aliases = new Map(db.legacy_ids.map(r => [r.previous_id, r.polis_id]));
const canonical = value => aliases.get(value.toUpperCase()) ?? value;
const refs = index(db.sources, 'source_id');
const publications = [...db.bibliography, ...db.other_references];
const papers = index(publications, 'record');
const sourcePapers = new Map(publications.flatMap(p=>p.source_keys.map(id=>[id,p])));
const publication = key => sourcePapers.get(key);
const reportPaper = r => r.pmid ? papers['MED:'+r.pmid] :
  r.database==='PubMed' ? papers['MED:'+r.identifier] :
  papers['DOI:'+(r.doi || (r.database==='DOI' && r.identifier))];
const geo = index(db.geo, 'accession');
const releases = index(db.releases, 'accession');
const hitQueries = new Map(db.hits.map(r => [r.database + ':' + r.identifier, r.query_ids]));
const archives = {
  'GEO DataSets':'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=',
  'BioProject':'https://www.ncbi.nlm.nih.gov/bioproject/',
  'DataCite':'https://doi.org/',
  'ArrayExpress':'https://www.ebi.ac.uk/biostudies/arrayexpress/studies/',
  'PRIDE':'https://www.ebi.ac.uk/pride/archive/projects/'
};
const decisions = db.repository_screen.map(r => ({
  ...r,
  query_ids:hitQueries.get(r.database + ':' + r.identifier),
  study_ids:releases[r.accession]?.study_ids || []
}));
const geofields = index(db.geo_fields, 'accession');
const permissions = index(db.access, 'accession');
const tasks = db.collation.map(r => {
  const {study_ids, repository, modalities, records, unit, url} = releases[r.accession];
  return {...r, study_ids, repository, modalities, records, unit, url};
});
// Use the edition beside this file, including when the download is a review branch.
const reviewURL = path => '../' + path;
const hr = index(db.hr_vilage, 'polis_id');
const protocols = index(db.dee_protocols, 'polis_id');
const populations = index(db.populations, 'population');
const vaccineEvidence = index(db.vaccine_evidence, 'polis_id');
const claimChecks = index(db.population_checks || [], 'claim_id');
const claims = db.counts.map(row => ({
  ...row, category:populations[row.population].category,
  check:claimChecks[row.claim_id]?.finding || 'unchecked',
  check_source:claimChecks[row.claim_id]?.source_url || '',
  check_note:claimChecks[row.claim_id]?.interpretation || '',
  notice_pmid:claimChecks[row.claim_id]?.notice_pmid || '',
  notice_effect:claimChecks[row.claim_id]?.notice_effect || '',
  notice_action:claimChecks[row.claim_id]?.notice_action || '',
  meaning:populations[row.population].meaning, caution:populations[row.population].caution
}));
const list = value => (Array.isArray(value) ? value : [value]).filter(x => x != null && x !== '');
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, ch => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
}[ch]));
const e = escapeHTML;
const fmt = x => x == null ? '—' : x.toLocaleString('en-US');
const join = values => list(values).map(e).join(' · ');
const sub = value => `<span class="subline">${e(value)}</span>`;
const external = (url, text) => `<a href="${e(url)}" target="_blank" rel="noopener noreferrer">${e(text)} ↗</a>`;
const cite = id => external(refs[id].url, refs[id].label);
const caseLink = r => external('risk-of-bias.html#'+r.item,'Assessment '+r.item);
const resultNote = r => r ? '<div class="result-note"><strong>'+e(r.result_exposure)+'</strong>'+
  sub(r.outcome+' · '+r.target_group)+sub((r.repeat_people?r.repeat_people+' repeat contributors · ':r.repeat==='X'?'':'Repeat count unresolved · ')+r.overall)+
  caseLink(r)+'</div>' : '';
const studyNotes = pid => {
  const rows=forStudy(pid);
  if(!rows.length)return '';
  return '<h3>Results by study group</h3><p class="help">The parent study and the selected result can cover different arms.</p>'+
    rows.map(r=>'<div class="note"><b>'+e(r.citation)+'</b> · '+external(r.publication_url,'PMID '+r.pmid)+
      resultNote(r)+sub(r.arm_reason)+'</div>').join('');
};
const loadNote = a => {
  const v=viralSources[a];
  if(!v)return '';
  return '<div class="result-note"><b>Virology reported · '+e(v.measure)+'</b>'+sub('Annotation · '+v.annotation)+
    sub(a==='GSE73072'?'DEE2 only · 118 scheduled follow-up pairs · 9 numeric pairs with matching reported hours · no verified simultaneous draws':
      v.verified_numeric_visit_link==='yes'?'Same participant and study day · '+v.caution:'No verified numeric link to a POLIS visit')+
    external('linkage.html#'+encodeURIComponent(a),'Linkage evidence')+'</div>';
};
function authorList(p) {
  if (!p) return '';
  return '<details><summary>'+e(p.citation)+'</summary>'+sub((p.authors||'').replaceAll('|',', '))+
    (p.byline_note?sub(p.byline_note):'')+'</details>';
}
function paperLink(key) {
  const p=publication(key);
  return cite(key)+(p?sub(p.publication_title)+authorList(p)+sub([p.journal,p.published||p.year,p.doi].filter(Boolean).join(' · ')):'');
}
const cites = ids => `<span class="links">${ids.map(cite).join('')}</span>`;
const links = ids => ids.map(k => `<button class="idlink" data-open="${e(k)}" title="${e(studies[k]?.name || recordsByID[k]?.name || (reportsByID[k]?reportTitle(reportsByID[k]):k))}">${e(k)}</button>`).join('');
const tag = name => {
  const style = ['Documented','Open','Catalogued','Read first','Included'].includes(name) ? 'good'
    : ['Watch','Candidate','Check terms','Request','Hold','Unresolved','Check linkage','Check labels','Unclear','Insufficient evidence'].includes(name) ? 'warn'
    : ['Managed','Combined','Pipeline','Registration','Alias','Assigned vaccine'].includes(name) ? 'cool' : 'soft';
  return `<span class="tag ${style}">${e(name)}</span>`;
};
const byStudy = (table, pid) => db[table].filter(r => r.study_ids.includes(pid));
const resources = pid => byStudy('releases', pid);
const mapped = pid => resources(pid).filter(r => r.role === 'Dataset');
const keyLink = r => external(r.url, r.accession);
const pairs = info => '<dl>' + Object.entries(info).map(([k,v]) => `<dt>${e(k)}</dt><dd>${v}</dd>`).join('') + '</dl>';
const filter = (label, get, options=null) => ({label,get,options});
const inspector = el('detail');
const byText = (x, y) => String(x ?? '').localeCompare(String(y ?? ''), 'en', {numeric:true});
const clean = x => String(x ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]/g,'');
const recordText = row => {
  const strings = Object.values(row).flat();
  const paper = reportPaper(row);
  if(paper)strings.push(paper.citation,paper.authors,paper.publication_title);
  const target = targetOf(row);
  if(target)strings.push(target.result_exposure,target.item,target.outcome,target.target_group);
  if(row.polis_id)for(const r of forStudy(row.polis_id))strings.push(r.pmid,r.item,r.citation);
  if(viralSources[row.accession])strings.push('viral load',viralSources[row.accession].measure,viralSources[row.accession].annotation);
  for (const key of (row.source_ids || (row.source_id ? [row.source_id] : []))) {
    strings.push(refs[key].label, refs[key].url);
    const p=publication(key);
    if(p)strings.push(...Object.values(p));
    if (key.startsWith('PMID')) strings.push(key.slice(4));
  }
  if (row.polis_id) {
    const pid = row.polis_id;
    if (row.identity) strings.push(studies[pid]?.name, studies[pid]?.programme);
    else strings.push(...resources(pid).flatMap(r => [r.accession, r.repository, geo[r.accession]?.bioproject]),
      hr[pid]?.hr_id, protocols[pid]?.duke_irb);
  }
  if (row.access==='Managed') strings.push('controlled access');
  if (row.accession) strings.push(geo[row.accession]?.bioproject, geo[row.accession]?.platform);
  for (const pid of row.study_ids || []) strings.push(studies[pid]?.name || recordsByID[pid]?.name, studies[pid]?.programme);
  return strings.filter(x => x != null).map(clean).join(' ');
};
const searched = new Map();
function match(row, term) {
  if (!searched.has(row)) searched.set(row, recordText(row));
  return term.trim().split(/\s+/).every(x => searched.get(row).includes(clean(canonical(x))));
}
const primaryStatus = r => mapped(r.polis_id).length
  ? [...new Set(mapped(r.polis_id).map(x => x.access))]
  : ['No primary release'];
const currentReports = db.reading_list.filter(r => r.reading_order);
const challenges = currentReports.filter(r => r.exposure === 'Challenge').length;
const stages = {screen:'First screen', full:'Full evidence'};
const strains = r => [...new Set(r.study_ids.flatMap(k => studies[k]?.subtype || []))].sort(byText);
const auditFields = Object.freeze({
  identity:'Identity', longitudinal_coverage:'Coverage', selection_missingness:'Selection and missingness',
  assay_provenance:'Assay provenance', reporting_consistency:'Reporting consistency', access_provenance:'Access provenance'
});
const fieldName = key => auditFields[key] || key.replaceAll('_',' ').replace(/^./,letter=>letter.toUpperCase());
const fieldChecks = new Map();
for (const row of db.field_checks || []) {
  if (!fieldChecks.has(row.polis_id)) fieldChecks.set(row.polis_id,[]);
  fieldChecks.get(row.polis_id).push(row);
}
const judgement = result => `<span class="judgement" data-result="${e(result)}">${e(result)}</span>`;
function fieldTrace(row){
  const urls = row.source_urls.split('|');
  return `<div class="trace"><b>${e(fieldName(row.field))}</b> · ${judgement(row.conclusion)}
    ${sub(row.adjudicator?'Adjudicated after “'+row.first+'” and “'+row.second+'”':'Readers agreed')}
    ${sub('Lines '+row.lines.replaceAll('|',', ')+' · '+row.sources.replaceAll('|',', '))}
    ${urls.map((url,i)=>external(url,urls.length>1?'Source '+(i+1):'Source')).join(' · ')}</div>`;
}
function pairing(row){
  const readings = fieldChecks.get(row.polis_id).filter(x=>x.kind==='link' && x.entity===row.accession);
  return `<details><summary>Evidence · ${fmt(row.disagreements)} adjudicated</summary>${readings.map(fieldTrace).join('')}</details>`;
}
const paths = {infection:'Controlled infection',vaccine_then_infection:'Vaccine then infection',vaccine:'Assigned vaccine'};
const outcomes = {include:'Included',exclude:'Excluded',unclear:'Unclear',unavailable:'Insufficient evidence'};
const plain = value => String(value || '').replaceAll('_',' ').replaceAll('|',', ');
const outcomeName = row => row.active==='yes'?outcomes[row.outcome]:'Superseded';
const uncertainty = r => r.active!=='yes'?'Reopened or changed':
  ['withheld','inconsistent'].includes(r.extraction)?'Facts withheld':
  ['unavailable','unclear'].includes(r.outcome)?'Unresolved eligibility':
  r.outcome==='include'?'With extracted fields':'Excluded';
function citationLabel(r){
  return external(r.url,r.database+' '+r.identifier)+authorList(reportPaper(r))+sub([r.journal,r.published].filter(Boolean).join(' · '));
}
function traceReview(r){
  const note = [r.seat_1+' · '+outcomes[r.decision_1],r.seat_2+' · '+outcomes[r.decision_2]];
  if(r.adjudication)note.push('Third reading · '+r.adjudication+' · '+plain(r.settle));
  return `<details class="evidence-trace"><summary>Readings and sources</summary>
    ${note.map(n=>sub(n)).join('')}${sub(r.sources)}${sub(r.locator)}
    ${r.citation_only_ids.length?sub('Citation only · '+r.citation_only_ids.join(', ')):''}
    ${r.report_only_refs.length?sub('Report references outside study mapping · '+r.report_only_refs.join(', ')):''}
    ${r.linked_registrations?.length?sub('Catalog registrations · '+r.linked_registrations.join(', ')):''}
    ${r.cites_publications.length?sub('Cites these publications')+r.cites_publications.map(p=>external('https://pubmed.ncbi.nlm.nih.gov/'+p+'/','PMID '+p)).join(' · '):''}
    ${r.cited_by_sources.length?sub('Cited by · '+r.cited_by_sources.join(', '))+external('publication-links.csv','Citation ledger'):''}
    ${r.received_check?sub('Population scope · '+r.number_scope)+sub('Received · '+r.received_check)+sub('Repeated · '+r.repeated_check)+external('denominator-checks.md','How counts were checked'):''}
    ${r.article_id?external('https://pmc.ncbi.nlm.nih.gov/articles/'+r.article_id+'/',r.article_id):''}
    ${r.doi?external('https://doi.org/'+r.doi,'DOI '+r.doi):''}</details>`;
}
function publicationNotice(r){
  if(!r.publication_check || ['no listed flag','outside PubMed check'].includes(r.publication_check))return '';
  const action = r.publication_check==='suspended' ? 'Suspend reuse' : plain(r.publication_check);
  return '<div class="publication-alert"><strong>'+e(action)+'</strong>'+
    sub(r.notice_action || r.publication_reasons.join(' · '))+
    r.notice_pmids.map(id=>external('https://pubmed.ncbi.nlm.nih.gov/'+id+'/','PMID '+id)).join(' · ')+
    external('publication-status.md','Notice history')+'</div>';
}
function populationNotice(r) {
  if(!r.notice_effect)return '';
  return '<div class="publication-alert"><strong>'+e(r.notice_effect==='suspend'?'Suspend reuse':r.notice_effect==='unresolved'?'Provisional count':'Correction reviewed')+'</strong>'+
    sub(r.notice_action)+(r.notice_pmid?external('https://pubmed.ncbi.nlm.nih.gov/'+r.notice_pmid+'/','Notice '+r.notice_pmid):external('publication-status.md','Indexed status'))+'</div>';
}
function extraction(r){
  if(r.active!=='yes')return sub('Earlier assessment superseded. Check the current queue.');
  if(r.eligibility_check==='disputed inclusion')return '<b>Disputed inclusion</b>'+sub('Set aside after another reading. Do not use its fields.')+external('rechecks.md','Review the disagreement');
  if(r.eligibility_check==='unresolved inclusion')return '<b>Facts withheld</b>'+sub('The additional reading could not confirm eligibility.');
  if(r.outcome!=='include')return e(plain(r.reason) || (r.outcome==='unclear'?'Eligibility needs clarification':'More source material needed'))+(r.duplicate_identifier?sub('Same item as '+r.duplicate_database+' '+r.duplicate_identifier):'');
  if(['withheld','inconsistent'].includes(r.extraction))return '<b>Facts withheld</b>'+sub('The eligibility check cannot restore missing fields.');
  if(r.confirmation==='set aside')return '<b>Set aside after confirmation</b>'+
    sub(r.confirmation_reasons.join(' · '))+external('confirmation.md','See the evidence rules')+
    sub('Earlier readings remain in the archive.');
  const counts=[r.exposed?'Received '+r.exposed:'',r.measured?'People measured repeatedly '+r.measured:'',r.visits?r.visits+' visits':''].filter(Boolean);
  const data=[plain(r.data_access),plain(r.registrations),plain(r.accessions)].filter(Boolean);
  return (r.confirmed_fields==='yes'?'<b>Supported in the stricter check</b><br>':'')+
    e((targetOf(r)?'Earlier extraction · ':'')+(paths[r.pathway]||''))+(r.confirmed_fields==='yes'?sub('Later check · '+r.group_check):'')+
    sub(plain(r.measures))+sub(counts.join(' · '))+(r.count_note?sub(r.count_note):'')+
    (r.count_warning&&(r.exposed||r.measured||r.analysis_claims.length||r.registration_check==='registration conflict')?sub(r.count_warning):'')+
    `<details><summary>Reported fields</summary>${sub(plain(r.specimens))}${sub(plain(r.assignment))}${sub(data.join(' · '))}
    ${r.profile_repeated?sub('Repeated profile · '+plain(r.profile_repeated)):''}
    ${sub('Extraction · '+r.extraction)}</details>`;
}
const linkCaution = r => /registration (conflict|separate|related)|provisional report link/i.test(r.locator)?
  sub('Check link · '+r.locator):'';
function reportCard(r) {
  return `<div class="note">${citationLabel(r)}<p>${e(r.short_title)}</p>${tag(outcomeName(r))} · ${e(r.level)}
    <div>${resultNote(targetOf(r))}${extraction(r)}</div>${linkCaution(r)}${traceReview(r)}
    ${r.related_ids.length?'<p>Shared identifiers · confirm overlap</p>'+links(r.related_ids):''}</div>`;
}
const hostSources = db.host_inventory || [];
const hostStats = db.host_collection;
const hostIntro = hostStats ?
  `<strong>${fmt(hostStats.samples)} sample rows from ${fmt(hostStats.series)} series.</strong> The local collection keeps the two source files on one index of ${fmt(hostStats.union_genes)} gene IDs. ${fmt(hostStats.shared_genes)} occur in every series. Units and time origins differ.` :
  'Compare sources across the local files.';
const hostEvidence = r => {
  const links = (db.extension_links || []).filter(x=>x.accession===r.accession);
  const citations = links.map(x=>{
    const evidence = [x.citation==='yes'?'GEO citation':'', x.title_match,
      x.accession_in_report==='yes'?'accession in report':'',...x.shared_accessions,...x.shared_registrations].filter(Boolean);
    return '<div class="trace">'+external(x.target_url,x.target_type+' '+x.target_id)+
      sub(evidence.join(' · '))+sub('Target · '+x.target_check)+'</div>';
  });
  if(r.named_report)citations.unshift(external(r.report_url,'Named report · PMID '+r.named_report)+
    sub('Report · '+(r.report_check || 'outside comparison'))+
    (r.report_pathway?sub('Earlier report pathway · '+paths[r.report_pathway]):'')+resultNote(byPMID[r.named_report]));
  return citations.length?'<details><summary>Source links</summary>'+citations.join('')+'</details>':'';
};
const sourceCounts = r => {
  if(!r.retained)return tag('No local rows')+sub(r.technical_status);
  return '<strong>'+fmt(r.retained)+' rows</strong>'+sub(fmt(r.labels)+' local labels')+
    sub(fmt(r.strict_samples)+' rows with visit coverage')+
    '<details><summary>File details</summary>'+sub(fmt(r.sheet_rows)+' listed samples')+
    sub(fmt(r.strict_labels)+' qualifying labels')+sub(fmt(r.genes)+' gene IDs')+sub(r.assay_units)+'</details>';
};
const hostPair = r => {
  if(r.confirmed==null)return sub(r.comparison);
  return '<strong>'+fmt(r.confirmed)+' rows</strong>'+sub(r.comparison)+
    (r.confirmed_groups.length?links(r.confirmed_groups):'')+
    '<details><summary>Comparison</summary>'+sub(fmt(r.consistent)+' before checking both records')+
    sub(fmt(r.complete)+' with support across all six domains')+qualification(r)+'</details>';
};
function hostTotal(rows) {
  const total=(subset,field)=>fmt(subset.reduce((sum,r)=>sum+(r[field]||0),0));
  const original=rows.filter(r=>r.local_file==='First file');
  const extra=rows.filter(r=>r.local_file==='Vaccine supplement');
  const card=(label,n,text)=>'<div><span>'+e(label)+'</span><strong>'+n+'</strong><small>'+e(text)+'</small></div>';
  return '<div class="file-totals" aria-live="polite">'+
    card('First file',total(original,'retained'),'sample rows')+
    card('With paired support',total(original,'confirmed'),'within the first file')+
    card('Vaccine supplement',total(extra,'retained'),'separate sample rows')+
    card('No local rows',fmt(rows.filter(r=>!r.retained).length),'source listings')+'</div>';
}
const pairResult = r => r.paired_rows==null?'No sample comparison':
  r.paired_rows?'Paired support':'No paired support';
const qualification = r =>
  (r.shared_material?sub('The deposit review also used this report.'):'')+
  (r.parent_status?.length?sub(r.parent_status.join(' · ')):'')+
  (r.trial_checks?.length?sub(r.trial_checks.join(' · ')):'');
const reportRoute = r => [...r.queries,...r.sources];
const reportSource = r => r.category==='pair'?'New reading pair':'Earlier external pair';
const reportVotes = r => ['first','second','adjudication'].filter(k=>r[k]).map(k=>
  sub(fieldName(k)+' · '+r[k]+' · lines '+r[k+'_lines'])).join('');
const reportCheck = r => (r.publication_status==='no listed flag'?e(r.publication_status):
  '<strong>'+e(r.publication_status)+'</strong>')+
  (r.notice_action?sub(r.notice_action)+external(r.notice_url,r.notice_pmid?'PMID '+r.notice_pmid:r.notice_position?'Notice '+r.notice_position:'Indexed status'):'')+
  r.other_versions.map(pmid=>'<br>'+external('https://pubmed.ncbi.nlm.nih.gov/'+pmid+'/','Related version '+pmid)).join('')+
  (r.related_notices.length?'<details><summary>Index links</summary>'+r.related_notices.map(value=>sub(value)).join('')+'</details>':'');
const reportOverlap = r => (!r.registries.length?sub('No listed registration'):'')+
  (r.publication_registries.length?sub('Citation')+join(r.publication_registries):'')+
  (r.assessment_registrations.length?sub('Earlier extraction')+join(r.assessment_registrations):'')+
  (r.possible_links.length?sub('Shared registration · verify groups')+links(r.possible_links):'');
const reportEarlier = r => r.category==='main'?
  (needsReview(r)?tag('Recheck')+'<br>':'')+'Main · '+e(r.main_status)+
    sub(r.comparison)+links(r.main_ids):links([r.polis_id])+sub('Provisional report ID');
const reportFiles = r => r.file_id.startsWith('E')?'2026-12-26.18/reference':'2026-12-26.20/reading-list';
const laterReport = r => {
  const result = phaseFor(r.database || (r.pmid?'PubMed':'DOI'),r.identifier || r.pmid || r.doi);
  if(!result)return '';
  const note=result.additional_support==='yes'?'Direct support in the separate assessment. Outside the main comparison.':
    result.additional_support==='no'?'Outside the supported infection set. The earlier bibliographic vote is preserved.':phaseText(result);
  return `<p><strong>Later review · ${e(phaseDesign[result.design])}</strong> ${e(note)}
      ${external('phase-review.md','Phase evidence')} · ${e(result.case_id)}</p>`;
};
function showReport(r) {
  el('drawerid').textContent=r.polis_id+'   /   individual publication';
  el('detailBody').innerHTML=`<h2 id="detailHeading">${e(reportTitle(r))}</h2>
    <p>${external(r.url,'Open publication')} · ${e(r.year)} · ${e(r.year_basis)}</p>
    ${authorList(reportPaper(r))}
    <p class="help">This provisional ID identifies one report. A positive reading establishes bibliographic support only. It cannot confirm a distinct study, population or data release.</p>
    <p>${external('linkage.html#'+encodeURIComponent(r.polis_id),'Viral load and host RNA for this record')}</p>
    ${resultNote(byPMID[r.pmid])}${laterReport(r)}
    ${pairs({'DOI':e(r.doi||'—'),'Earlier report design':e(r.pathway),'Publication check':reportCheck(r),
      'Routes':join(reportRoute(r)),'Possible overlap':reportOverlap(r)})}
    <h3>${e(reportSource(r))}</h3>
    <p>${e(r.file_id)} · ${e(r.material)} · ${e(r.basis)}</p>${reportVotes(r)}
    <p>A slash separates assignment and repeat observation citations. Vertical bars separate numbered lines.</p>
    <p>${external(reviewURL('data/review/history/'+reportFiles(r)+'/lines.csv'),'Line locations')} ·
      ${external(reviewURL('docs/reference-reading.md'),'Reading criteria')} · ${external('additional-review.md','Results and limits')}</p>`;
  if(!inspector.open)inspector.showModal();
  inspector.scrollTop=0;
  el('close').focus({preventScroll:true});
}
const evidencePhase = (database,identifier) => {
  const row = phaseFor(database,identifier);
  return row ? sub('Phase review · '+phaseDesign[row.design]+' · '+phaseText(row)) : '';
};
const phaseLabel = (row,key) => row[key+'_support']==='yes'?tag('Supported'):e(phaseObserved[row[key]]);
const phaseEarlier = r => (r.main_status?sub('Earlier decision · '+r.main_status):'')+
  (r.population_check?sub('Population · '+r.population_check):'')+
  (r.bibliography?sub('Bibliographic code · '+r.bibliography):'');
const phaseLevel = r => r.study_link==='catalog link'?'Existing catalog link':
  r.study_link==='provisional record'?'Individual provisional record':r.study_link;
const phaseChecks = r => '<details><summary>Readings and checks</summary>'+
  sub(r.case_id+' · '+r.first+' / '+r.second+(r.adjudication?' → '+r.adjudication:''))+
  (r.differences.length?sub('Differed · '+r.differences.join(', ')):'')+
  (r.same_text_as.length?sub('Same excerpt as '+r.same_text_as.join(', ')):'')+
  (r.repeat_count_available?sub('Number measured repeatedly available · '+r.repeat_count_available):'')+
  (r.received_count_available?sub('Number who received intervention available · '+r.received_count_available):'')+
  (r.all_barriers.length?sub('Reasons · '+r.all_barriers.join(' · ')):'')+
  sub('Publication · '+r.publication_check)+(r.notice_action?sub(r.notice_action):'')+
  (r.registration_check?sub('Registration · '+r.registration_check):'')+
  (r.registration_ids.length?sub('Reported · '+r.registration_ids.join(', ')):'')+
  (r.linked_registrations.length?sub('Catalog registrations · '+r.linked_registrations.join(', ')):'')+
  (r.conflicting_ids.length?sub('Disputed ID · '+r.conflicting_ids.join(', ')):'')+
  (r.publication_registries.length?sub('Index mentions · '+r.publication_registries.join(', ')):'')+
  (r.possible_links.length?sub('Possible overlap only')+links(r.possible_links):'')+
  (r.reported_separately.length?sub('Separate · '+r.reported_separately.join(', ')):'')+
  (r.shared_registrations.length?sub('Possible overlap · '+r.shared_registrations.join(', ')):'')+
  '</details>';
const viewPanel = r => [r.panel==='infection'?'Original infection panel':r.panel==='sequential'?'Sequential panel':
  r.panel==='shortlist only'?'Additional shortlist reports':'Separate checks', r.shortlist==='yes'?'Earlier shortlist':''];
const views = {
  bias: {
    label:'Risk of bias', rows:appraised, noun:'outcomes',
    help:`<strong>One selected result per paper.</strong> Filter by the people who contributed, separately from the original selection. The 19-report infection panel includes a mixed result. The selected placebo analysis in FLU010 is infection only. No result met the low-risk standard. ${external('risk-of-bias.html','Full reasons and evidence')} · ${external('risk-of-bias.html#viral-load','Viral load and omics')} · ${external('result-groups.csv','Group decisions')}`,
    placeholder:'Find a PMID, ID, author, measurement or study',
    filters:[filter('All result groups',r=>r.result_exposure),filter('Earlier selections',viewPanel),
      filter('All judgments',r=>r.overall),filter('All priorities',r=>r.priority),
      filter('All repeat evidence',r=>r.repeat_evidence),filter('All counts',r=>r.repeat_people?'Count supported':'Without exact count')],
    heads:['Report','Selected measurement','Group contributing','Repeat contributors','Risk and follow-up'],
    keys:['citation','outcome','result_exposure','repeat_people','overall'],
    cells:r=>[
      '<b>'+e(r.citation)+'</b>'+sub(r.item)+' '+external(r.publication_url,'PMID '+r.pmid)+'<br>'+links(r.study_ids),
      e(r.outcome)+sub(r.window)+sub(r.population),
      '<strong>'+e(r.result_exposure)+'</strong>'+sub(r.target_group)+sub(r.arm_reason)+sub('Parent · '+r.parent_design),
      '<strong>'+e(r.repeat_people||'—')+'</strong>'+sub(r.repeat_evidence)+'<details><summary>Count evidence</summary>'+sub(r.repeat_reason)+sub(r.overlap)+'</details>',
      tag(r.overall)+sub(r.priority)+caseLink(r)+sub(r.verification)]
  },
  shortlist: {
    label:'Shortlist', rows:db.reading_list, noun:'reports', preset:{0:'Current list'},
    help:`<strong>The original order reflects visit coverage.</strong> Use the later paper and deposit checks to choose what to read.
      Paired support counts sample rows, including repeat visits. The two checks can share a source.
      <button class="linkbutton" data-tab="phases">Review controlled infection evidence</button> · ${external('confirmation.md','Compare eligibility evidence')}
      AI agents made the decisions. No person has checked them. ${external(reviewURL('docs/ai-screening.md'),'How the list was made')} · ${external('host-sources.md','Source checks for the expression file')} · <button class="linkbutton" data-tab="files">Compare host data</button>`,
    placeholder:'Search by study, PMID, trial, series or profile',
    filters:[
      filter('All reports', r=>[r.reading_order?'Current list':null,r.track],
        ['Current list',...new Set(db.reading_list.map(r=>r.track))]),
      filter('All exposures', r=>r.exposure),
      filter('Paper check',r=>r.report_check),filter('Sample comparison',pairResult),
    ],
    heads:['Order','Report','Profile','Coverage','What to check'],
    keys:['reading_order','name','profile',r=>r.person_labels ? r.reference_plus_two/r.person_labels : null,'question'],
    cells:r=>[
      (r.reading_order?`<b class="position">${e(r.reading_order)}</b>`:'')+tag(r.track)+sub(r.exposure),
      `<strong>${e(r.name)}</strong>`+sub('Original · '+r.status.replaceAll('_',' '))+
        (r.report_check?tag('Paper · '+r.report_check)+sub(r.report_group):'')+
        external(r.report_url,'PMID '+r.pmid)+'<br>'+(links(r.study_ids)||sub('New lead'))+resultNote(byPMID[r.pmid]),
      e(r.profile)+(r.study_ids.length?sub(strains(r).join(' · ')):'<br>')+external(r.source_url,r.accession)+
        (r.deposit_check?sub('Deposit · '+r.deposit_check)+sub(r.deposit_group):'')+
        (r.trial?'<br>'+external(r.trial_url,r.trial):'')+
        (r.companion?sub('Separate series')+external(r.companion_url,r.companion)+sub('Possible groups')+links(r.companion_ids):''),
      (r.person_labels?`<strong>${fmt(r.reference_plus_two)} of ${fmt(r.person_labels)}</strong>`+
        sub((r.distinct_pairs/r.person_labels).toFixed(1)+' visits each')+
        sub(fmt(r.distinct_pairs)+' person visits in '+fmt(r.samples)+' rows'):'<span class="muted">—</span>')+
        sub('Subject key · '+r.label_basis)+
        (r.paired_rows==null?sub('No sample comparison'):
          '<strong>'+fmt(r.paired_rows)+' paired rows</strong>'+sub(fmt(r.complete_rows)+' across all six checks')),
      e(r.question)+sub(r.population_context)+`<details><summary>Evidence</summary>${e(r.locator)}${qualification(r)}</details>`
    ],
  },
  phases: {
    label:'Infection evidence', rows:phaseRows, noun:'records', pageSize:50,
    preset:{0:'Conservative set'},
    help:`<strong>Which records show repeated observations after controlled infection?</strong> Use <button class="linkbutton" data-tab="bias">Risk of bias</button> for current result groups and counts. The earlier participant accounting identified ${external('controlled-quality.html','three higher-confidence reports')}. The earlier selection below requires agreement on the population and design, direct evidence in the infection period and no unresolved publication or registration conflict. Some IDs identify only one report. Multiple reports may describe the same study. Check both periods separately. A retrospective AI reading found explicit repetition of the same measure in at least some of the same people for ${fmt(explicitPhases.length)} of ${fmt(selectedPhases.length)} selected records.
      <button class="linkbutton" data-preset="explicit" data-tab="phases">Show explicit follow-up</button> · ${external('repeat-evidence.md','How repetition was checked')} · ${external('explicit-repeats.csv','Explicit records')} · ${external('controlled-index.md','Group by ID')} ·
      ${external('phase-review.md','Methods and exclusions')} · ${external('phase-review.csv','Every assessment')} · ${external(reviewURL('docs/phase-reading.md'),'Four-code key')} · ${external(reviewURL('data/review/history/2026-12-26.22/phases/readings.csv'),'All readings')}`,
    placeholder:'Find a POLIS ID, trial, PMID, phase file or reason',
    filters:[filter('All records',phaseGroup),filter('All link types',phaseLevel),
      filter('All designs',r=>phaseDesign[r.design]),filter('All source types',r=>r.database),
      filter('Vaccination period',r=>phaseObserved[r.vaccine]),filter('Infection period',r=>phaseObserved[r.infection]),
      filter('Evidence level',r=>r.level),filter('Reasons for holding',r=>r.all_barriers),
      filter('Registration sensitivity',r=>r.exclude_multi_registration==='yes'?'Retained after multi-ID check':
         r.exclude_multi_registration==='no'?'Outside stricter set':'Not assessed'),
      filter('Count of people measured repeatedly',r=>r.repeat_count_available==='yes'?'Count available':
         r.repeat_count_available==='no'?'No retained count':'Not assessed'),
      filter('Within-person evidence',repeatGroup),filter('Basis for repetition',r=>repeatByCase[r.case_id]?.evidence_basis),
      filter('Initial readers',r=>repeatByCase[r.case_id]?.both_readers_explicit==='yes'?'Both support repetition':'Fewer than two support repetition')],
    heads:['Record','Assignment','Vaccination period','Infection period','Evidence decision'],
    keys:['identifier',r=>phaseDesign[r.design],'vaccine_support','infection_support',phaseGroup],
    cells:r=>[
      external(r.url,r.identifier)+sub(r.database+' · '+r.level)+links(r.study_ids)+sub(phaseLevel(r)),
      resultNote(targetOf(r))+e((targetOf(r)?'Earlier phase · ':'')+phaseDesign[r.design])+sub(phaseContribution[r.contribution])+phaseEarlier(r),
      phaseLabel(r,'vaccine'),phaseLabel(r,'infection')+
        (repeatByCase[r.case_id]?sub('Later reading · '+repeatByCase[r.case_id].evidence_basis):''),
      tag(phaseGroup(r))+(r.first_barrier?sub(r.first_barrier):'')+
        (r.publication_check!=='no listed flag'?sub('Publication · '+r.publication_check):'')+
        (r.shared_registrations.length?sub('Check shared registration'):'')+phaseChecks(r)]
  },
  files: {
    label:'Host data', rows:hostSources, noun:'source listings',
    help:`${hostIntro} Rows include repeat visits. Paired support applies to the first file and requires a consistent link plus eligibility support in both the report and the deposit. These decisions share evidence. Reuse rights remain unresolved.
      ${external('linkage.html','Viral load and host RNA')} · ${external('viral-load.csv','Controlled audit CSV')} · ${external(reviewURL('docs/host-collection.md'),'Collection guide')} · ${external('host-collection.csv','Coverage by series')} ·
      ${external('host-sources.md','First file')} · ${external('host-extension.md','Vaccine supplement')} · ${external('host-inventory.csv','All listings')}
      <div id="file-totals"></div>`,
    placeholder:'Find a series, POLIS ID, report or reason for exclusion',
    filters:[filter('All file groups',r=>r.local_file),filter('All comparisons',r=>r.comparison),
      filter('Deposit pathway',r=>paths[r.record_pathway]||'No retained pathway'),
      filter('Deposit review',r=>r.record_check),filter('Listed access',r=>r.listed_access)],
    heads:['Source','File coverage','Paired support','Deposit review','Access and limits'],
    keys:['accession','retained','confirmed','record_check','listed_access'],
    cells:r=>[
      keyLink(r)+sub(r.database+' · '+r.role)+links(r.study_ids),
      (r.retained?tag(r.local_file):'')+sourceCounts(r),
      hostPair(r)+hostEvidence(r)+loadNote(r.accession),
      tag(r.record_check)+sub(paths[r.record_pathway] || 'No retained pathway')+evidencePhase(r.database,r.accession)+
        (r.group_check?sub('Later check · '+r.group_check):''),
      tag(r.listed_access)+sub(r.access_evidence)+(r.note?sub(r.note):'')+
        '<details><summary>Reuse</summary>'+sub('Analysis · '+r.analysis)+sub('Redistribution · '+r.redistribution)+
        (r.terms_url?external(r.terms_url,'Source terms'):'')+'</details>'
    ]
  },
  review: {
    label:'Full review', rows:assessed, noun:'records', pageSize:50,
    help:`<strong>One row per advanced record.</strong> AI agents used the best available evidence, sometimes a title or abstract. Reports can describe the same people. CSV export includes all filtered pages. ${external('screening.csv','Current decisions')} include any replacements. ${external('review-findings.md','Methods and findings')} · ${external('availability.md','Later evidence')} · ${external('unresolved-evidence.csv','Unresolved records')} · ${external('rechecks.md','Eligibility checks')} · ${external('retained-records.csv',fmt(retained)+' earlier extractions')} · ${external('confirmation.md','Stricter evidence rules')} · ${external('confirmed-records.csv',fmt(confirmed)+' supported records')}. Filter to Supported records, then choose “same pathway” to require agreement in the later population check. Other rows preserve earlier decisions. ${external('denominator-checks.md','How participant counts were checked')} · ${external('publication-status.md','Publication notices')}`,
    placeholder:'Search by POLIS ID, trial, PMID, title, journal or measurement',
    filters:[filter('All decisions',outcomeName), filter('Earlier exposure labels',r=>paths[r.pathway]),
      filter('All source types',r=>r.database),filter('All evidence levels',r=>r.level),
      filter('All review rounds',r=>'Round '+r.round),filter('All field statuses',uncertainty),
      filter('All follow-up results',checkLabel),filter('All records',fieldSet),
      filter('All confirmation results',evidenceSet),filter('Later population check',r=>r.group_check),
      filter('All count scopes',r=>r.number_scope),filter('All publication checks',r=>r.publication_check),
      filter('Later evidence on unresolved records',laterResult),filter('Selected result group',r=>targetOf(r)?.result_exposure)],
    heads:['Source','Title or resource','Review decision','Eligibility and fields','POLIS IDs'],
    keys:['identifier','short_title',outcomeName,'pathway','study_ids'],
    cells:r=>[citationLabel(r)+sub('Round '+r.round),e(r.short_title || 'Title unavailable')+sub(r.level)+traceReview(r),
      tag(outcomeName(r))+sub(r.agreement)+laterDetails(r)+evidencePhase(r.database,r.identifier)+(r.eligibility_check?sub('Recheck · '+r.eligibility_check):''),resultNote(targetOf(r))+publicationNotice(r)+extraction(r),links(r.study_ids)+linkCaution(r)+
      (r.related_ids.length?' <details><summary>Shared IDs</summary>'+sub('Check overlap')+links(r.related_ids)+'</details>':'') || '—']
  },
  additional: {
    label:'More papers', rows:[...newReports,...comparedReports], noun:'publications', pageSize:50,
    preset:{0:'Additional reports'},
    help:`<strong>Separate bibliographic screen.</strong> Additional reports have support in limited excerpts. IDs are provisional. Earlier overlaps include ${comparedReports.length-noComparison} comparable decisions and ${noComparison} unavailable earlier records. Shared trial references are leads only. Retractions and other publication holds are excluded from the new IDs.
      ${external('additional-review.md','Methods and agreement')} · ${external('additional-screening.csv','All decisions')} · ${external('additional-alerts.csv','Notices and unchecked sources')} · ${external('all-records.csv','All POLIS IDs')}`,
    placeholder:'Find an author, POLIS ID, PMID, DOI or trial',
    filters:[filter('Both groups',reportGroup),filter('All reported designs',r=>r.pathway||'No supported design'),
      filter('Reading source',reportSource),filter('All routes',reportRoute),filter('Publication check',r=>r.publication_status),
      filter('Compare decisions',r=>[r.comparison,needsReview(r)?'Recheck':'']),filter('Trial overlap',r=>r.possible_links.length?'Shared registration':'No identified overlap'),
      filter('All years',r=>r.year)],
    heads:['Report ID or earlier decision','Publication','Bibliographic reading','Publication check','Possible overlap'],
    keys:[r=>r.polis_id||r.main_status,'year',r=>r.pathway||r.decision,'publication_status','registries'],
    cells:r=>[reportEarlier(r),
      external(r.url,reportTitle(r))+authorList(reportPaper(r))+sub([r.year,r.year_basis].filter(Boolean).join(' · '))+
        (r.doi && r.pmid?sub(r.doi):'')+sub('Routes · '+reportRoute(r).join(' · ')),
      resultNote(byPMID[r.pmid])+tag(r.decision)+' '+e((byPMID[r.pmid]?'Earlier label · ':'')+r.pathway)+sub(reportSource(r)+' · '+r.file_id)+sub(r.material==='abstract'?'Selected abstract text':r.material)+
        '<details><summary>Readings</summary>'+e(r.basis)+reportVotes(r)+
        sub('Assignment / repeat observation lines for eligible readings')+'</details>',
      reportCheck(r)+evidencePhase(r.database || (r.pmid?'PubMed':'DOI'),r.identifier || r.pmid || r.doi),reportOverlap(r)]
  },
  studies: {
    label:'Studies', rows:db.studies, noun:'records',
    help:`<strong>The initial inventory has ${fmt(stats.catalog_records)} records.</strong> Open a record to inspect its evidence. Multiple records can describe the same study. ${external('all-records.csv','Every POLIS ID')} · <button class="linkbutton" data-tab="review">Main assessments</button> · <button class="linkbutton" data-tab="additional">Additional reports</button>`,
    placeholder:'Find a study, protocol, trial, PMID or accession',
    filters:[
      filter('All dispositions', r=>r.disposition, Object.keys(db.definitions.dispositions)),
      filter('All exposure pathways', r=>r.pathway, Object.keys(db.definitions.pathways)),
      filter('All subtypes', r=>r.subtype),
      filter('All modalities', r=>r.modalities),
      filter('Dataset access', primaryStatus),
      filter('Scope check', r=>r.scope_check),
    ],
    heads:['ID','Study','Disposition','Subtype','Host measurements','Datasets','Year'],
    keys:['polis_id','name','disposition','subtype','modalities',r=>mapped(r.polis_id).length,'year'],
    cells:r => {
      const has = mapped(r.polis_id);
      const badge = has.length ? `<strong>${has.length}</strong> ${sub(primaryStatus(r).join(' · '))}`
        : `<span class="muted">—</span>${resources(r.polis_id).length ? sub('Other links') : ''}`;
      return [`<span class="mono">${e(r.polis_id)}</span>`,
        `<button data-open="${e(r.polis_id)}" class="name" aria-haspopup="dialog">${e(r.name)}</button>${sub(r.programme)}`,
        tag(r.disposition)+sub(r.pathway),join(r.subtype),join(r.modalities),badge,e(r.year ?? '—')+sub(r.year_basis)];
    },
  },
  appraisals: {
    label:'Appraisals', rows:db.appraisals || [], noun:'pairings',
    help:'<strong>Read each domain separately.</strong> AI agents assessed evidence for each proposed study and release link. Open Evidence for the readings and sources. A supported access route cannot grant permission to reuse data.',
    placeholder:'Find a study ID, series, resource or judgment',
    filters:Object.entries(auditFields).map(([field,label])=>filter(label,r=>r[field])),
    heads:['Study and release','Identity','Coverage','Selection and missingness','Assay','Consistency','Access'],
    keys:['polis_id',...Object.keys(auditFields)],
    cells:r=>[links([r.polis_id])+'<br>'+keyLink(r)+sub(r.role+' · '+r.access)+pairing(r),
      ...Object.keys(auditFields).map(k=>judgement(r[k]))],
  },
  counts: {
    label:'Populations', rows:claims, noun:'claims',
    help:'<strong>Read each count in context.</strong> One row gives a denominator for one group. People can appear in several rows. A blank parent means no subset relationship is asserted. Expand a label for its definition. Two AI readers checked the original claims. Exclude disputed values from confirmed counts.',
    placeholder:'Find a POLIS ID, claim, population or source',
    filters:[filter('All labels',r=>r.population),filter('All categories',r=>r.category),
      filter('All studies',r=>r.study_ids),filter('All evidence types',r=>r.basis),filter('All trace statuses',r=>r.trace_status),
      filter('All check results',r=>r.check)],
    heads:['Claim','Study','Population','People','Study-specific definition','Source and locator'],
    keys:['claim_id','study_ids','population','people','definition','locator_source'],
    cells:r=>[e(r.claim_id)+(r.parent_claim?sub('Subset of '+r.parent_claim):''),links(r.study_ids),
      `<details><summary>${e(r.population)}</summary>${e(r.meaning)}${sub(r.caution)}</details>`,
      `<strong>${fmt(r.people)}</strong>${sub(r.basis)}${sub(r.check)}`,e(r.definition)+sub(r.check_note)+populationNotice(r),
      (r.locator_source?cite(r.locator_source)+sub(r.locator):cites(r.source_ids))+sub(r.trace_status)],
  },
  releases: {
    label:'Releases', rows:db.releases, noun:'resources',
    help:'<strong>Count primary assays by filtering for Dataset.</strong> Managed means controlled access. Approval is required for the underlying files. Open can mean a public listing. Check the date and use permissions.',
    placeholder:'Find an accession, BioProject, study or repository',
    filters:[filter('All roles',r=>r.role,Object.keys(db.definitions.roles)),filter('All access',r=>r.access),
      filter('All repositories',r=>r.repository),filter('All modalities',r=>r.modalities)],
    heads:['Resource','Role','Access','Study','Records','Coverage and selection'],
    keys:['accession','role','access','study_ids','records','modalities'],
    cells:r=>[keyLink(r)+sub(r.repository)+(geo[r.accession]?sub(geo[r.accession].bioproject):''),
      tag(r.role),tag(r.access)+sub(permissions[r.accession].evidence_type),links(r.study_ids),fmt(r.records)+(r.unit?sub(r.unit):''),
      `<strong>${join(r.modalities)}</strong>${sub(r.selection_note)}`],
  },
  collation: {
    label:'Collation plan', rows:tasks, noun:'public listings',
    help:`<strong>Start with the mixed GEO series.</strong> Each primary public listing has a next step and an acceptance check. See the ${external(reviewURL('docs/open-data-plan.md'),'full plan')}.`,
    placeholder:'Find a study, accession, modality or next step',
    filters:[filter('All priorities',r=>String(r.priority)),filter('All stages',r=>r.status),
      filter('All repositories',r=>r.repository),filter('All modalities',r=>r.modalities),filter('Reuse terms',r=>r.reuse_status)],
    heads:['Priority','Resource','Records','Study','Next action','Acceptance check'],
    keys:['priority','accession','records','study_ids','next_step','acceptance'],
    cells:r=>[`<strong>${r.priority}</strong> `+tag(r.status)+sub(r.owner_role),
      keyLink(r)+sub(r.repository)+sub(r.modalities.join(' · ')),
      fmt(r.records)+sub(r.unit||'Unit pending'),links(r.study_ids),
      e(r.next_step)+sub(r.reuse_status)+external(r.terms_url,r.terms_level+' terms')+
        `<details><summary>${e(r.terms_date)}</summary>${e(r.terms_note)}${r.verified_use?sub(r.verified_use):''}</details>`,
      e(r.acceptance)],
  },
  coverage: {label:'Figure 1',help:'<strong>Coverage by study and modality.</strong> Symbols show evidence of access. Multiple records can point to the same release.'},
  trials: {
    label:'Trial screen', rows:db.trials, noun:'registrations',
    help:'<strong>These are preliminary registry decisions.</strong> Enrollment includes estimates and may cover controls or other arms. Posted results do not establish an omics release.',
    placeholder:'Find a trial ID, catalog record or reason',
    filters:[filter('All decisions',r=>r.decision),filter('All statuses',r=>r.status),filter('Enrollment type',r=>r.enrollment_type)],
    heads:['Trial','Status','Enrollment','Results','Decision','Reason'],
    keys:['trial_id','status','enrollment','results_posted','decision','basis'],
    cells:r=>[external(r.url,r.trial_id)+sub('Start '+(r.start_date||'unknown')),
      e(r.status.replaceAll('_',' '))+sub('Updated '+(r.last_update||'unknown')),
      fmt(r.enrollment)+sub(r.enrollment_type||'Type unknown'),
      r.results_posted===null?'Unknown':r.results_posted?'Posted':'No',tag(r.decision),
      links(r.study_ids)+`<div class="small">${e(r.basis)}</div>`],
  },
  archive: {
    label:'Repository screen', rows:decisions, noun:'identifiers',
    help:'<strong>These are preliminary archive decisions.</strong> Aliases include mirrors, versions and component files. A screened-out hit can still refer to a relevant paper. The retained resource and its study links appear separately.',
    placeholder:'Find a DOI, accession, study, query ID or reason',
    filters:[filter('All archives',r=>r.database),filter('All decisions',r=>r.decision),
      filter('All queries',r=>r.query_ids)],
    heads:['Identifier','Decision','Retained resource','Review note','Queries'],
    keys:['identifier','decision','accession','note','query_ids'],
    cells:r=>[external(archives[r.database]+r.identifier,r.identifier)+sub(r.database),
      tag(r.decision), r.accession?keyLink(releases[r.accession])+'<br>'+links(r.study_ids):'—',
      e(r.note),join(r.query_ids)],
  },
  history: {
    label:'Historical papers', rows:db.historical, noun:'citations',
    help:'<strong>A bibliography for resolving older studies.</strong> A paper can cover multiple trials. A workbook row can be a study arm or a total. Linked reports recur in the main catalog.',
    placeholder:'Find an author, title, DOI, PMID or year',
    filters:[filter('All topics',r=>r.topic),filter('All decisions',r=>r.decision),
      filter('All sources',r=>[r.hct_rows.length?'HCT review':'',r.carrat_reference?'Carrat bibliography':'',r.review_sources.length?'':'PubMed additions'].filter(Boolean))],
    heads:['Year','Paper','Topic','Reference trail','Decision','Linked study'],
    keys:['year','first_author','topic','review_sources','decision','study_ids'],
    cells:r=>[e(r.year),paperLink(r.source_id)+sub(r.source_id),e(r.topic),
      (r.carrat_reference?cite('CARRAT')+sub('Reference '+r.carrat_reference):'')+
      (r.hct_rows.length?cite('HCT-DATA')+sub('Rows '+r.hct_rows.join(', ')):'')+
      (!r.review_sources.length?'PubMed search':''),e(r.decision),links(r.study_ids)||'—'],
  },
  sources: {
    label:'Sources', rows:db.sources, noun:'sources',
    help:'<strong>Evidence behind individual records.</strong> Use the publication or registry ID when author names recur. Repository links are also available in Releases.',
    placeholder:'Find an author, paper, trial ID or URL',
    filters:[filter('All source types',r=>r.type)],
    heads:['Source ID','Source','Type','Study links'],
    keys:['source_id','label','type',r=>linkedStudies(r.source_id).length],
    cells:r=>[`<span class="mono">${e(r.source_id)}</span>`,paperLink(r.source_id),e(r.type),links(linkedStudies(r.source_id))||'—'],
  },
  methods: {label:'Methods',help:'<strong>How to read these results.</strong> This public evidence map uses AI reviewers. Findings have no human sign-off.'},
};
function linkedStudies(sid) {
  return [...new Set([
    ...db.studies.filter(r=>r.source_ids.includes(sid)).map(r=>r.polis_id),
    ...['counts','overlaps','requests','releases'].flatMap(t=>db[t].filter(r=>r.source_ids.includes(sid)).flatMap(r=>r.study_ids)),
    ...db.historical.filter(r=>r.source_id===sid).flatMap(r=>r.study_ids),
  ])].sort();
}
let view = defaultView, filtered = [], direction = 1, sortKey = null, pageStart = 0;
const optionsHTML = (opt) => opt.map(v=>`<option value="${e(v)}">${e(v)}</option>`).join('');
function table(heads, rows, opts={}) {
  const header = heads.map((h,i)=>{
    const sorted = opts.sortable && sortKey===i;
    const aria = sorted?` aria-sort="${direction>0?'ascending':'descending'}"`:'';
    const special = opts.studies && i===1 ? ' class="studycol"' : opts.studies && i===4?' class="modalcol"':'';
    const name = opts.sortable?`<button data-sort="${i}" title="Sort by ${e(h)}">${e(h)}<span aria-hidden="true">${sorted?(direction>0?' ↑':' ↓'):' ↕'}</span></button>`:e(h);
    return `<th scope="col"${aria}${special}>${name}</th>`;
  }).join('');
  const body = rows.map((row,i)=>{
    const attrs=opts.studies?` data-pid="${e(filtered[i].polis_id)}"`:'';
    return `<tr${attrs}>${row.map((c,j)=>`<td data-label="${e(heads[j])}"><div class="inner">${c}</div></td>`).join('')}</tr>`;
  }).join('');
  return `<div class="tablebox"><table><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table></div>`;
}
function filterView(keepPage=false){
  if(keepPage!==true)pageStart=0;
  const v=views[view];
  const term=el('search').value;
  if(el('sort-order'))el('sort-order').value=sortKey===null?'':sortKey+':'+direction;
  const selected=v.filters.map((_,i)=>el('filter'+i).value);
  filtered=v.rows.filter(r=>(!term||match(r,term))&&v.filters.every((f,i)=>!selected[i]||list(f.get(r)).includes(selected[i])));
  if (sortKey!==null) {
    const key=v.keys[sortKey], val=typeof key==='function'?key:r=>r[key];
    filtered.sort((a,b)=>{
      const x=val(a), y=val(b);
      if(x==null||y==null)return Number(x==null)-Number(y==null);
      return direction*byText(x,y);
    });
  }
  el('reset').disabled=!term&&selected.every((value,i)=>value===(v.preset?.[i]||''))&&sortKey===null;
  el('export').disabled=!filtered.length;
  el('counter').innerHTML=`<span role="status" aria-live="polite"><b>${filtered.length}</b> of ${v.rows.length} ${v.noun}</span>`+
    (view==='studies'?'<span>Dataset counts exclude mirrors and companions. Year basis is shown below each year.</span>':'');
  if(view==='files')el('file-totals').innerHTML=hostTotal(filtered);
  const visible=v.pageSize?filtered.slice(pageStart,pageStart+v.pageSize):filtered;
  if(v.pageSize && filtered.length>v.pageSize) {
    el('counter').innerHTML+=`<span class="paging"><button id="earlier" ${pageStart?'':'disabled'} aria-label="Previous page">←</button>
      ${fmt(pageStart+1)}–${fmt(pageStart+visible.length)} <button id="later" ${pageStart+visible.length<filtered.length?'':'disabled'} aria-label="Next page">→</button></span>`;
    for(const [id,sign] of [['earlier',-1],['later',1]]){
      el(id).onclick=()=>{
        pageStart+=sign*v.pageSize;
        filterView(true);
        el(el(id).disabled?(sign>0?'earlier':'later'):id).focus({preventScroll:true});
      };
    }
  }
  el('results').innerHTML=filtered.length?
    table(v.heads,visible.map(v.cells),{sortable:true,studies:view==='studies'}):
    `<div class="empty"><b>No matching records</b><button class="linkbutton" data-tab="${view}">Clear filters</button></div>`;
}
function buildFilters(v) {
  const filters=v.filters.map((f,i)=>{
    const opts=f.options || [...new Set(v.rows.flatMap(r=>list(f.get(r))))].sort(byText);
    return `<label><span class="sr">${e(f.label)}</span><select id="filter${i}"><option value="">${e(f.label)}</option>${optionsHTML(opts)}</select></label>`;
  }).join('');
  const sorting=v.heads.map((h,i)=>`<option value="${i}:1">${e(h)} · ascending</option><option value="${i}:-1">${e(h)} · descending</option>`).join('');
  el('tools').innerHTML=`<div class="searchbar"><label class="search">
    <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke-width="1.8" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="m12.75 12.75 5.4 5.4"/></svg>
    <span class="sr">${e(v.placeholder)}</span><input type="search" id="search" placeholder="${e(v.placeholder)}"></label>
    <button class="quiet" id="export" title="Export the current filtered table">Save CSV ↓</button></div>
    <div class="filterbar">${filters}<button id="reset">Reset</button></div>
    <label class="sort-menu"><span class="sr">Sort results</span>
      <select id="sort-order" aria-label="Sort results"><option value="">Sort by · default order</option>${sorting}</select></label>`;
  setPlaceholder();
  el('search').addEventListener('input',filterView);
  for(const f of el('tools').querySelectorAll('.filterbar select')) f.addEventListener('change',filterView);
  el('sort-order').addEventListener('change',event=>{
    const ordered=event.target.value;
    [sortKey,direction]=ordered?ordered.split(':').map(Number):[null,1];
    filterView();
  });
  el('reset').onclick=()=>{changeView(view); el('search').focus();};
  el('export').onclick=exportCSV;
}
const narrow = matchMedia('(max-width:520px)');
function setPlaceholder(){
  if(!el('search')) return;
  const short = {shortlist:'Study, ID or profile',studies:'Study or ID',counts:'Study, group or claim',releases:'Study or accession',sources:'Name or DOI',
    bias:'PMID, author or outcome',phases:'ID, trial or report',files:'Series, ID or report',additional:'ID, DOI or trial',review:'ID, trial, title or assay',appraisals:'Study, ID or judgment',collation:'Accession or next step',history:'Author or title',trials:'Trial ID or reason',archive:'DOI or accession'};
  el('search').placeholder = narrow.matches && short[view] ? short[view] : views[view].placeholder;
}
narrow.addEventListener('change',setPlaceholder);
function showStudy(pid){
  if(Object.hasOwn(reportsByID,pid))return showReport(reportsByID[pid]);
  const r=studies[pid];
  if (!r) {
    const entry=recordsByID[pid];
    if(!entry)return;
    el('drawerid').textContent=pid+'   /   '+entry.type;
    el('detailBody').innerHTML=`<h2 id="detailHeading">${e(entry.name)}</h2>
      <p class="help">AI readings of records. A shared identifier alone cannot establish a common arm or a unique person.</p>
      <p>${external('linkage.html#'+encodeURIComponent(pid),'Viral load and host RNA for this record')}</p>
      ${studyNotes(pid)}${recordsFor(pid).map(reportCard).join('')}`;
    if(!inspector.open)inspector.showModal();
    inspector.scrollTop=0;
    el('close').focus({preventScroll:true});
    return;
  }
  const counts=claims.filter(x=>x.study_ids.includes(pid)), related=byStudy('overlaps',pid), files=resources(pid);
  const reqs=byStudy('requests',pid), trials=byStudy('trials',pid);
  const h=hr[pid], pr=protocols[pid];
  const prior=view==='studies'?filtered.findIndex(x=>x.polis_id===pid):-1;
  el('drawerid').textContent=pid+'   /   '+(forStudy(pid).length?'Parent · ':'')+r.pathway;
  const notes=(items,fn)=>items.map(x=>`<div class="note">${fn(x)}</div>`).join('');
  let content=`<h2 id="detailHeading">${e(r.name)}</h2>
    <p>${tag(r.disposition)} &nbsp; ${e(r.programme)} &nbsp; · &nbsp; ${join(r.subtype)}</p>
    <div class="notebox">${e(r.evidence_note)}</div>`;
  content+=pairs({'Year':e(r.year ?? '—')+' · '+e(r.year_basis),'Design':e(r.design),
    'Specimens':join(r.specimens),'Measurements':join(r.modalities),'Scope check':e(r.scope_check)});
  content+=`<p class="help">${e(db.definitions.dispositions[r.disposition])} ${e(db.definitions.pathways[r.pathway])}</p>`;
  content+=studyNotes(pid);
  content+='<p>'+external('linkage.html#'+encodeURIComponent(pid),'Viral load and host RNA for this record')+'</p>';
  const audit = fieldChecks.get(pid) || [];
  if(audit.length){
    const records=audit.filter(x=>x.kind==='record');
    const groups=audit.filter(x=>x.kind==='group');
    const appraised=(db.appraisals || []).filter(x=>x.polis_id===pid);
    content+='<h3>AI source checks</h3><p class="help">These findings apply to the selected source passages. No person has checked them.</p>';
    const conflicts=audit.filter(x=>x.conclusion.startsWith('conflicting'));
    if(conflicts.length)content+=`<p class="audit-warning">Conflicting evidence for ${conflicts.map(x=>e(x.entity)+' · '+e(fieldName(x.field))).join(', ')}.</p>`;
    content+='<details><summary>Record evidence · '+e(records.find(r=>r.field==='repeated_host_measures')?.conclusion)+'</summary>'+records.map(fieldTrace).join('')+'</details>';
    for(const group of new Set(groups.map(r=>r.entity))){
      const title=db.groups.find(x=>x.group_id===group)?.label;
      content+='<details><summary>'+e(group)+' · '+e(title)+'</summary>'+groups.filter(x=>x.entity===group).map(fieldTrace).join('')+'</details>';
    }
    if(appraised.length)content+='<details><summary>Study and release links ('+appraised.length+')</summary>'+notes(appraised,x=>
      keyLink(x)+pairs(Object.fromEntries(Object.entries(auditFields).map(([k,label])=>[label,judgement(x[k])])))+pairing(x))+'</details>';
  }
  const reviewed = recordsFor(pid);
  if(reviewed.length)content+=`<details><summary>Reviewed sources (${reviewed.length})</summary><p class="help">A catalog citation can refer to several groups. Check each source.</p>${reviewed.map(reportCard).join('')}</details>`;
  const check=vaccineEvidence[pid];
  if(check)content+='<h3>Assigned vaccination</h3>'+pairs({
    'Assignment':e(check.assignment_locator),'Repeated measure':e(check.repeated_measure),
    'Repeated observations':e(check.repeated_host_locator),
    'Still to check':e(check.open_question)})+cites(check.source_ids);
  if(pr){
    content+='<h3>Published study information</h3>'+pairs({
      'Duke protocol':e(pr.duke_irb),'Study year':e(pr.report_year),
      'Reported subset':fmt(pr.report_people)+' people'})+cites(pr.source_ids);
  }
  const plan=tasks.filter(x=>x.study_ids.includes(pid));
  if(plan.length)content+='<h3>Data collation</h3>'+notes(plan,x=>
    `${keyLink(x)} · ${tag(x.status)} ${e(x.reuse_status)}<p>${e(x.next_step)}</p>
    ${external(x.terms_url,x.terms_level+' terms')} · ${e(x.terms_date)}${sub(x.terms_note)}`);
  if(h)content+='<h3>Source crosswalk · HR-VILAGE</h3>'+pairs({
    'Source label':`<span class="mono">${e(h.hr_id)}</span>`,
    'Coverage':fmt(h.subjects)+' subjects · '+fmt(h.observations)+' observations',
    'Material':e(h.specimen)+' · '+e(h.platform),
    'Relative days':h.observed_days.map(x=>String(+x.toFixed(4))).join(', '),
  })+'<p class="help">Day values are rounded here for display. The downloadable metadata preserves source precision.</p>';
  content+='<h3>Population evidence</h3>';
  if (counts.length) content+='<p class="help">These groups can overlap. Read each definition before comparing counts.</p>'+notes(counts,x=>
    `<span class="metric">${fmt(x.people)}</span> <b>${e(x.population)}</b> ${x.study_ids.length>1?links(x.study_ids):''}<p>${e(x.definition)}</p>${populationNotice(x)}
    <details><summary>How to read this label</summary>${e(populations[x.population].meaning)} ${e(populations[x.population].caution)}</details>
    <p class="help">${e(x.claim_id)}${x.parent_claim?' · Subset of '+e(x.parent_claim):''} · ${e(x.basis)} · ${e(x.check)} · ${e(x.trace_status)}${x.locator?' · '+cite(x.locator_source)+' · '+e(x.locator):''}</p>${cites(x.source_ids)}`);
  else content+='<p class="muted">No separately verified population claim recorded.</p>';
  const registrations=db.registrations.filter(x=>x.polis_id===pid);
  if(registrations.length)content+='<h3>Registration links</h3>'+notes(registrations,x=>
    `${cite(x.source_id)} · ${e(x.relationship)}${sub(x.locator)}`);
  if (trials.length) content+='<h3>Registry enrollment</h3>'+notes(trials,x=>
    `${external(x.url,x.trial_id)} · ${e(x.status.replaceAll('_',' '))}<p>${fmt(x.enrollment)} enrolled or planned · ${e(x.enrollment_type||'Type unspecified')} · Updated ${e(x.last_update||'—')}</p>`);
  content+='<h3>Releases and related records</h3>';
  content+=files.length?notes(files,x=>{
    const g=geo[x.accession], a=geofields[x.accession], rights=permissions[x.accession];
    return `${keyLink(x)} &nbsp; ${tag(x.access)} ${tag(x.role)}
      <p>${join(x.modalities)}${x.records===null?'':' · '+fmt(x.records)+' '+e(x.unit)}</p>
      <p>${e(x.selection_note)}</p>${x.access==='Managed'?sub(db.definitions.access.Managed):''}
      <p class="help">Analysis · ${e(rights.analysis)} &nbsp; Redistribution · ${e(rights.redistribution)}<br>
      ${external(rights.evidence_url,rights.evidence_type)} · ${e(rights.as_of)} · ${e(rights.locator)}</p>`+(g?
      `<p class="help">${e(g.bioproject)} · ${e(g.platform)} · ${e(a.samples)} sample records<br>
        Structured fields include ${e(a.characteristic_names.join(', '))}.${a.distinct_pairs!==null?
          ' '+fmt(a.distinct_pairs)+' distinct person and time pairs within the full series.':''}</p>`:'')+cites(x.source_ids);
  }):'<p class="muted">No release mapped in this review. An unpublished or controlled dataset may still exist.</p>';
  if(reqs.length)content+='<h3>Access follow-up</h3>'+notes(reqs,x=>`<b>${e(x.channel)}</b> · ${e(x.status)} · ${e(x.owner_role)} · ${e(x.modalities.join(', '))}<p>${e(x.evidence_note)}</p>${cites(x.source_ids)}`);
  if(related.length)content+='<h3>Shared participants and conflicting links</h3>'+notes(related,x=>
    `<b>${e(x.relationship)}</b> ${links(x.study_ids.filter(k=>k!==pid))}<p>${e(x.interpretation)}</p>${cites(x.source_ids)}`);
  const relatedReports=byStudy('related_reports',pid);
  if(relatedReports.length)content+='<h3>Related publications and reuse</h3>'+notes(relatedReports,x=>
    `<b>${e(x.focus)}</b> ${links(x.study_ids.filter(k=>k!==pid))}<p>${e(x.interpretation)}</p>${cite(x.source_id)}`);
  const notices=db.notices.filter(n=>r.source_ids.includes('PMID'+n.pmid));
  if(notices.length)content+='<h3>PubMed updates to review</h3>'+notes(notices,n=>
    `${cite('PMID'+n.pmid)} · ${e(n.notice_type)} · ${/^\d+$/.test(n.related_pmid)?external('https://pubmed.ncbi.nlm.nih.gov/'+n.related_pmid+'/',n.related_pmid):e(n.related_pmid)}`);
  content+='<h3>Study sources</h3>'+cites(r.source_ids);
  const papersForStudy=r.source_ids.filter(k=>publication(k));
  if(papersForStudy.length)content+=`<details><summary>Article titles and authors (${papersForStudy.length})</summary>${notes(papersForStudy,paperLink)}</details>`;
  if (prior>=0)content+=`<div class="detailnav">${prior>0?`<button class="linkbutton" data-open="${filtered[prior-1].polis_id}">← Previous record</button>`:'<span></span>'}
    ${prior<filtered.length-1?`<button class="linkbutton" data-open="${filtered[prior+1].polis_id}">Next record →</button>`:''}</div>`;
  el('detailBody').innerHTML=content;
  if(!inspector.open) inspector.showModal();
  inspector.scrollTop=0;
  el('close').focus({preventScroll:true});
}
const traceLabels={
  'outside seed families':'Outside starting-study families',
  'not screened':'Absent from earlier screening',
  'two seeds':'Require at least two starting publications'
};
function traceGroups(trace){
  return [trace.fresh,...trace.pathways,...trace.eras,...trace.checks];
}
function traceView(trace){
  if(!trace)return '';
  const w=trace.workload;
  const groups=traceGroups(trace);
  return `<h3>What did citation tracing add?</h3>
    <p>On the third panel, two AI readers assessed ${fmt(trace.reviewed)} reports. ${fmt(trace.unclear)} remained unclear.
       The baseline includes all 48 searches and the existing supplementary routes. Tracing added one step backward and forward from ${fmt(trace.seeds)} publications.</p>
    <div class="tracePanel">
      <label for="traceGroup">Compare retrieval on the same eligible reports</label>
      <select id="traceGroup">${groups.map((m,i)=>`<option value="${i}">${e(traceLabels[m.panel]||(i===0?'All eligible reports':m.group))}</option>`).join('')}</select>
      <div id="traceScore" aria-live="polite"></div>
      <details id="traceReview">
        <summary>Inspect reports and screening decisions</summary>
        <div class="traceControls">
          <label for="traceFilter">Show</label>
          <select id="traceFilter">
            <option value="added">Added by tracing</option>
            <option value="all">All eligible reports</option>
            <option value="missed">Still missing</option>
            <option value="action">Needs screening follow-up</option>
            <option value="unclear">Unclear in the earlier review</option>
            <option value="unavailable">Earlier evidence unavailable</option>
            <option value="absent">Absent from earlier screening</option>
          </select>
          <button class="linkbutton" id="saveTrace">Save selection as CSV ↓</button>
        </div>
        <div id="traceList" aria-live="polite"></div>
      </details>
    </div>
    <p>The panel fell short of 100 eligible reports. It contained no controlled infection reports without prior vaccination. An eligible report in this comparison does not change an earlier screening decision.</p>
    <p>${external('citation-benchmark.md','Methods and exact intervals')} · ${external('citation-results.csv','Eligible reports')} · ${external('citation-links.csv','Links by starting publication')}</p>
    <div class="traceWork">
      <div><b>${fmt(w.all.targets)}</b>Linked records</div>
      <div><b>${fmt(w.all.queue)}</b>Outside earlier screening</div>
      <div><b>${fmt(w.two_seeds.queue)}</b>Queue entries with two or more seeds</div>
    </div>
    <p>${external('citation-queue.html','Explore the queue offline')} · ${external('citation-queue.csv','Full queue CSV')} · ${external('citation-screening.csv','Compare screening decisions')} · ${external('citation-prior-misses.csv','Earlier misses revisited')}</p>
    <p>The two-seed rule found all three additions here but missed six of 13 earlier examples. Single links remain available for review.</p>`;
}
function bindTrace(trace){
  if(!trace)return;
  const groups=traceGroups(trace);
  const show=()=>{
    const m=groups[Number(el('traceGroup').value)];
    const value=(label,key)=>`<div class="benchmarkBar"><span>${label}</span>
      <progress max="${m.denominator}" value="${m[key]}" aria-label="${label} retrieval"></progress>
      <b>${m[key]}/${m.denominator} · ${Number(m[key+'_pct']).toFixed(1)}%</b></div>`;
    const goal=m.goal_pct?` ${e(m.result)} for a ${m.goal_pct}% goal.`:'';
    el('traceScore').innerHTML=m.denominator?
      value('Baseline','original')+value('Traced','expanded')+
      `<p><strong>${m.expanded-m.original} added.</strong> Traced 95% reference interval ${Number(m.lower_95_pct).toFixed(1)}–${Number(m.upper_95_pct).toFixed(1)}%.${goal}</p>`:
      '<p>Untested. No eligible reports in this group.</p>';
    const filter=el('traceFilter').value;
    const group=trace.rows.filter(r=>
      (m.group==='All'||m.group===r.era||m.group===r.pathway)&&
      (m.panel!=='outside seed families'||r.seed_family==='no')&&
      (m.panel!=='not screened'||r.in_frame==='no'));
    const change=r=>m.panel==='two seeds'&&r.two_seed_combined==='no'?'missed':r.change;
    const rows=group.filter(r=>filter==='all'||filter===change(r)||(filter==='action'&&r.follow_up)||filter===r.screening_status);
    const labels={added:'Added',missed:'Missed',retained:'Found at baseline'};
    el('traceList').innerHTML=`<p>${rows.length} of ${group.length} eligible reports in this group</p>`+
      (rows.length?`<ul>${rows.map(r=>`<li>${external(r.url,r.report_id)} · ${e(r.year)} · ${e(r.pathway)} · ${labels[change(r)]}
        ${sub((r.distinct_seeds?r.distinct_seeds+' distinct starting publication'+(r.distinct_seeds===1?'':'s')+' · '+(r.direction==='both'?'both directions':r.direction):'No citation link')+' · Earlier screening '+r.screening_status)}
        ${r.follow_up?sub(r.follow_up):''}</li>`).join('')}</ul>`:'');
    el('saveTrace').disabled=!rows.length;
    el('saveTrace').onclick=()=>writeCSV(rows,'citation-selection');
  };
  el('traceGroup').onchange=show;
  el('traceFilter').onchange=show;
  show();
}
function benchmarkView(search){
  if(!search)return '';
  const known=search.known;
  const fields=[search.fresh,...search.pathways,...search.eras];
  return `<h3>Earlier benchmark · wider vaccination searches</h3>
    <p>The current ${fmt(search.queries.length)} searches returned ${fmt(search.hits)} distinct database identifiers. All ${fmt(search.pmids)} direct PubMed hits have a screening record. The expanded search keeps both wider vaccination queries. Study assignment and observed follow-up remain required for eligibility.</p>
    <p><label for="benchmarkGroup">Compare combined retrieval on the second panel</label>
      <select id="benchmarkGroup">${fields.map((r,i)=>`<option value="${i}">${i===0?'All eligible reports':e(r.group)}</option>`).join('')}</select></p>
    <div id="benchmarkScore" aria-live="polite"></div>
    <p>Two AI reviewers independently read ${fmt(search.reviewed)} reports. ${fmt(search.unclear)} remained unclear. The small infection and sequential groups leave substantial uncertainty. On the known reports used to revise the search, retrieval rose from ${known.original}/${known.denominator} to ${known.expanded}/${known.denominator}.</p>
    <p>${external('expanded-benchmark.md','Full benchmark and uncertainty')} · ${external('benchmark-fresh.csv','Report trace')} · <button class="linkbutton" id="saveActiveQueries">Save current search terms as CSV ↓</button></p>
    <details id="benchmarkReview"><summary>Review ${search.follow_up.length} misses and screening discrepancies</summary>
      <p>Of ${search.fresh.expanded} fresh reports located, ${search.screening.positive||0} had an earlier positive screen. The earlier votes remain unchanged.</p>
      <label for="benchmarkFilter">Show</label>
      <select id="benchmarkFilter">
        <option value="all">All reports for follow-up</option>
        <option value="miss">Missed by the search</option>
        <option value="negative">Retrieved and excluded</option>
        <option value="unclear">Retrieved and unclear</option>
        <option value="unavailable">Retrieved with unavailable evidence</option>
      </select>
      <p><button class="linkbutton" id="saveBenchmark">Save these reports as CSV ↓</button></p>
      <div id="benchmarkList" aria-live="polite"></div>
    </details>`;
}
function bindBenchmark(search){
  if(!search)return;
  const fields=[search.fresh,...search.pathways,...search.eras];
  const score=()=>{
    const row=fields[Number(el('benchmarkGroup').value)];
    const value=(label,key)=>`<div class="benchmarkBar"><span>${label}</span>
      <progress max="${row.denominator}" value="${row[key]}" aria-label="${label} retrieval"></progress>
      <b>${row[key]}/${row.denominator} · ${Number(row[key+'_pct']).toFixed(1)}%</b></div>`;
    el('benchmarkScore').innerHTML=row.denominator?
      value('Original','original')+value('Expanded','expanded')+
      `<p>Expanded 95% reference interval ${Number(row.lower_95_pct).toFixed(1)}–${Number(row.upper_95_pct).toFixed(1)}%. ${e(row.result)} for a ${row.goal_pct}% goal.</p>`:
      '<p>Untested. There were no eligible reports in this group.</p>';
  };
  const follow=()=>{
    const filter=el('benchmarkFilter').value;
    const rows=search.follow_up.filter(r=>filter==='all'||(filter==='miss'?r.combined==='no':r.combined==='yes'&&r.screening_status===filter));
    el('benchmarkList').innerHTML=`<p>${fmt(rows.length)} of ${fmt(search.follow_up.length)} reports</p><ul>${rows.map(r=>
      `<li>${external(r.url,r.report_id)} · ${e(r.year)} · ${e(r.pathway)} · ${r.combined==='no'?'Missed':e(r.screening_status)}${r.screening_keys.length?' · '+join(r.screening_keys):''}</li>`).join('')}</ul>`;
    el('saveBenchmark').disabled=!rows.length;
    el('saveBenchmark').onclick=()=>writeCSV(rows,'benchmark-follow-up');
  };
  el('benchmarkGroup').onchange=score;
  el('benchmarkFilter').onchange=follow;
  el('saveActiveQueries').onclick=()=>writeCSV(search.queries,'current-queries');
  score();
  follow();
}
function showMethods(){
  const definitions=group=>pairs(Object.fromEntries(Object.entries(db.definitions[group]).map(([k,v])=>[k,e(v)])));
  el('results').innerHTML=`<div class="textblock">
    <h2>What the review covers</h2>
    <p>${e(db.snapshot.scope)}. The same people must have host measurements at two or more visits, including a post-exposure measurement. A baseline can count. A trial may assign influenza vaccination without any deliberate infection. Treat later controlled infection as a separate episode. Exclude observational vaccination, natural experiments and natural-exposure studies.</p>
    <h3>Exposure pathways</h3>${definitions('pathways')}
    <p>Review the actual arm. The infection pathway retains the seasonal influenza A restriction. Check trial-assigned influenza vaccines separately, including live attenuated or multivalent vaccines. These labels guide screening and do not confirm eligibility.</p>
    ${traceView(db.citation_search)}
    ${benchmarkView(db.expanded_search)}
    <h3>Original screening frame</h3>
    <p>${stats.queries} original searches were supplemented by citation tracing, direct checks of study and repository pages, the published Duke study descriptions and the pinned HR-VILAGE metadata. The counts below describe that original review. Search hits include false positives.</p>
    ${pairs(Object.fromEntries(Object.entries(stats.database_hits).map(([k,v])=>[k,fmt(v)])))}
    <p>The ${db.trials.length} registry hits and ${decisions.length} repository hits have preliminary decisions. PubMed citations in the catalog are selected references. Older or unindexed studies can be missing.</p>
    <p>${external(reviewURL('docs/protocol.md'),'Review protocol')} · ${external(reviewURL('docs/ai-and-governance.md'),'AI and responsibilities')} · ${external(reviewURL('catalog/screening.csv'),'Screening queue')} · ${external(reviewURL('docs/update.md'),'Reproduction guide')}</p>
    <h3>What screening involves</h3>
    <p>${fmt(stats.raw_search_hits)} query matches reduce to ${fmt(stats.distinct_hits)} distinct database identifiers. Other routes add ${fmt(db.review_status.supplemental)}. The ${fmt(db.review_status.records)} records include citations, registrations and repository listings. A study can have several records.</p>
    <p><strong>${reviewerNote}</strong>
    Two readers assessed available titles and summaries. Records retained after screening received two full-evidence readings and a third opinion on differences. A full-evidence reading can rely on partial text.
    ${fmt(db.review_status.stages.screening_excluded)} records were excluded on title and summary, and ${fmt(db.review_status.stages.full_attempt_recorded)} received the next review using the best available material.
    ${fmt(db.review_status.included)} are included. ${fmt(db.review_status.stages.unclear)} are unclear and ${fmt(db.review_status.stages.unavailable)} lack enough evidence. Sensitivity is unknown.</p>
    <p><button class="linkbutton" data-tab="review">Browse the full review</button> · ${external('review-findings.md','Evidence and agreement')} · ${external('all-records.csv','Index of all POLIS IDs')} · ${external('rechecks.md','Eligibility rechecks')}</p>
    <p>The <button class="linkbutton" data-tab="phases">infection evidence review</button> checks actual repeated observations separately after vaccination and after controlled infection. ${fmt(selectedPhases.length)} records meet the conservative infection criteria. ${external('phase-review.md','Review the reasons and limits')}</p>
    <p>The separate <button class="linkbutton" data-tab="additional">bibliographic screen</button> identified ${fmt(newReports.length)} additional reports after publication holds. ${external('reference-coverage.md','Original retrieval test')} · ${external('additional-review.md','Additional findings')}</p>
    <p>The <button class="linkbutton" data-tab="shortlist">${currentReports.length} shortlisted reports</button> were selected for visit coverage. Later assessments set aside ${currentReports.filter(r=>r.report_check==='set aside').length} reports.</p>
    <p>The screening CSV gives the decision for every record. The ${external(reviewURL('data/review/README.md'),'review folder guide')} explains the columns and the vote ledger. Trial and repository notes are preliminary. See the ${external(reviewURL('docs/vaccination.md'),'vaccine screening examples')} and ${external(reviewURL('data/README.md'),'data and access definitions')}.</p>
    <h3>Repository decisions</h3>${pairs(stats.repository_decisions)}
    <p><button class="linkbutton" data-tab="archive">Inspect the decisions</button> · <button class="linkbutton" id="saveQueries">Save original search terms as CSV ↓</button></p>
    <p>The historical register contains ${stats.historical_references} citation leads, including ${stats.historical_linked} with a study link. The review also tracks ${stats.related_reports} supplementary report mappings, including reuse of existing study participants.</p>
    <h3>Counting rules</h3><p>The ${stats.catalog_records} initial records include ${stats.dispositions.Documented} documented study records. A record can span multiple cohorts or reuse participants. No unique-person total is reported.</p>
    <p><button class="linkbutton" data-tab="counts">Explore population claims and definitions</button> or <button class="linkbutton" id="savePopulations">save the glossary as CSV ↓</button>.</p>
    <h3>Study and release links</h3>
    <p>Two AI agents checked each proposed pairing and a third settled differing judgments. ${external(reviewURL('catalog/appraisals.md'),'Appraisal methods and conflicts')} · ${external(reviewURL('catalog/field-checks.csv'),'Full field checks')} · ${external(reviewURL('data/review/history/2026-12-26.5/appraisals/pointers.csv'),'Source lines')}</p>
    <h3>Outstanding checks on documented records</h3>
    ${pairs(stats.documented_by_scope)}
    <p>Wild-type wording refers to a report. Registry wording describes a registration. Neither settles arm eligibility. Verify each arm independently. Definition review flags ambiguous terminology such as a report using both recombinant and wild-type descriptions.</p>
    <h3>Record categories</h3>
    ${definitions('dispositions')}
    <h3>Dataset access</h3><p>The public listing count includes previously reported listings with role Dataset and access Open. Check the date and source. Redistribution rights require a separate check. A candidate release can be public before its parent trial is established. The local host-data companion retains separate assay scales. No individual measurements are in this catalog.</p>
    ${definitions('access')}
    <p>Managed records comprise ${stats.managed_roles.Dataset} primary datasets, ${stats.managed_roles.Ancillary} ancillary resources and ${stats.managed_roles.Index} index. An index can point to an existing dataset.</p>
    <h3>How each resource is used</h3>${definitions('roles')}
    <h3>Source credit and study identifiers</h3>
    <p>Each catalog record has one POLIS ID. We credit HR-VILAGE for the original subset labels and metadata. ${stats.hr_rows} influenza subsets from ${stats.hr_series} series contribute ${stats.hr_subject_entries} subject entries and ${fmt(stats.hr_observations)} observations to HR-VILAGE. The public DEE records can be checked against Liu and colleagues, Table 1.</p>
    <p>${cites(['HR','HRPUB','HROVER','HR-DESC','LIU','DUKE'])}</p>
    <h3>Participant and visit identifiers</h3>
    <p>Retain study, episode, local person, relative time, specimen, assay and replicate identifiers. Preserve fractional days. Repeated measures can share a time point. Collapsing by day alone loses information.</p>
    <h3>What remains uncertain</h3>
    <p>The review has not resolved consent, all original protocol identities, the interpretation of wild type across programmes or the completeness of released files. The historical references are screening leads. Confirm identifiers, study arms and permitted uses before any import.</p>
    <p>${cites(['CARRAT','HCT','HCT-DATA','GEO-B','R-PAPER','T-PAPER'])}</p>
    <button class="quiet" id="saveJSON">Save complete metadata as JSON ↓</button></div>`;
  el('saveJSON').onclick=()=>download('polis.json','application/json',JSON.stringify(db,null,2)+'\n');
  bindTrace(db.citation_search);
  bindBenchmark(db.expanded_search);
  el('saveQueries').onclick=()=>writeCSV(db.queries,'queries');
  el('savePopulations').onclick=()=>writeCSV(db.populations,'populations');
}
function changeView(name,preset={}) {
  if (!Object.hasOwn(views,name)) name=defaultView;
  view=name;
  filtered=[]; direction=1; sortKey=null;
  const v=views[view];
  showStats(name);
  for(const btn of el('tabs').querySelectorAll('button')){
    if(btn.dataset.tab===name)btn.setAttribute('aria-current','page');
    else btn.removeAttribute('aria-current');
  }
  el('explanation').innerHTML=v.help;
  for (const id of ['tools','counter','results'])el(id).replaceChildren();
  el('tools').hidden=!v.rows;
  el('figure').hidden=name!=='coverage';
  if(v.rows){
    buildFilters(v);
    for(const [k,value] of Object.entries({...v.preset,...preset}))el('filter'+k).value=value;
    filterView();
  }else if(name==='methods')showMethods();
}
function download(name,type,source){
  const url=URL.createObjectURL(new Blob([source],{type:type+';charset=utf-8'}));
  const link=document.createElement('a');
  link.href=url;link.download=name;document.body.appendChild(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function exportCSV(){
  if (!filtered.length)return;
  const entries = view==='studies' ? filtered.map(r=>({...r,
    accessions:resources(r.polis_id).map(x=>x.accession),
    dataset_access:primaryStatus(r),
    source_links:r.source_ids.map(k=>refs[k].url),
    source_citations:r.source_ids.map(k=>publication(k)?.citation||'')
  })) : ['sources','history'].includes(view) ? filtered.map(r=>{
    const paper = r.source_id?publication(r.source_id):reportPaper(r);
    return {...r,reference_citation:paper?.citation||'',authors:paper?.authors||''};
  }) : filtered;
  writeCSV(entries,view);
}
function writeCSV(entries,name){
  const keys=Object.keys(entries[0]);
  const field=v=>{
    let out=Array.isArray(v)?v.join('|'):String(v??'');
    if (/^[=+\-@\t\r]/.test(out))out="'"+out;
    return '"'+out.replaceAll('"','""')+'"';
  };
  const text=[keys.join(','),...entries.map(r=>keys.map(k=>field(r[k])).join(','))].join('\r\n');
  download('polis-'+name+'.csv','text/csv','\uFEFF'+text+'\r\n');
}
el('saveFig').onclick=()=>download('figure-1.svg','image/svg+xml',el('figure').querySelector('svg').outerHTML);
const shortLabels = {counts:'Counts',collation:'Plan',history:'History',trials:'Trials',archive:'Archives'};
const tabs = [defaultView,...Object.keys(views).filter(id=>id!==defaultView)];
el('tabs').innerHTML=tabs.map(id=>{
  const v=views[id];
  const label=shortLabels[id]?`<span class="longlabel">${e(v.label)}</span><span class="abbrev">${e(shortLabels[id])}</span>`:e(v.label);
  return `<button data-tab="${id}" aria-label="${e(v.label)}">${label}</button>`;
}).join('');
const catalogStats=[
  [stats.catalog_records,'initial records','studies',''],
  [stats.dispositions.Documented,'documented records','studies','documented'],
  [stats.open_datasets.length,'public listings','releases','open']
];
const shortlistStats=[
  [challenges,'challenge reports','shortlist','challenge'],
  [currentReports.length-challenges,'vaccine reports','shortlist','vaccine'],
  [activeInclusions,'active AI inclusions','review','included']
];
const fileStats=['First file','Vaccine supplement','No local rows'].map((label,i)=>[
  hostSources.filter(r=>r.local_file===label).length,['first file sources','supplement sources','without rows'][i],
  'files',['firstFile','extraFile','noFile'][i]
]);
const additionalStats=[
  [newReports.length,'additional reports','additional','added'],
  [comparedReports.length,'earlier overlaps','additional','compared'],
  [comparedReports.filter(needsReview).length,'for recheck','additional','recheck']
];
const phaseStats=[
  [selectedPhases.length,'conservative records','phases','conservative'],
  [selectedPhases.filter(r=>r.study_link==='catalog link').length,'with catalog links','phases','priorLinks'],
  [phaseRows.length,'all files checked','phases','allPhases']
];
const presets={
    explicit:{0:'Conservative set',10:'Explicit follow-up'},
  conservative:{0:'Conservative set'},priorLinks:{0:'Conservative set',1:'Existing catalog link'},allPhases:{0:''},
  added:{0:'Additional reports'},compared:{0:'Earlier overlaps'},recheck:{0:'Earlier overlaps',5:'Recheck'},
  firstFile:{0:'First file'},extraFile:{0:'Vaccine supplement'},noFile:{0:'No local rows'},
  included:{0:'Included'}, open:{0:'Dataset',1:'Open'}, documented:{0:'Documented'},
  challenge:{1:'Challenge'}, vaccine:{1:'Vaccine'}
};
function showStats(name) {
  const group=['shortlist','files','additional','phases'].includes(name)?name:'catalog';
  if(el('stats').dataset.group===group)return;
  el('stats').dataset.group=group;
  const values=group==='shortlist'?shortlistStats:group==='files'?fileStats:group==='additional'?additionalStats:group==='phases'?phaseStats:catalogStats;
  el('stats').innerHTML=values.map(([n,label,tab,preset])=>
    `<button data-tab="${tab}" data-preset="${preset}"><b>${n}</b><span>${label}</span></button>`).join('');
}

document.addEventListener('click',event=>{
  const node=event.target.closest('button');
  if(node?.dataset.open){showStudy(node.dataset.open);return;}
  if(node?.dataset.tab){
    changeView(node.dataset.tab,presets[node.dataset.preset] || {});
    const active=el('tabs').querySelector('[aria-current]');
    if(active.offsetLeft+active.offsetWidth>el('tabs').scrollLeft+el('tabs').clientWidth||active.offsetLeft<el('tabs').scrollLeft)
      active.scrollIntoView({block:'nearest',inline:'nearest'});
    return;
  }
  if(node?.hasAttribute('data-sort')){
    const i=+node.dataset.sort;
    direction=i===sortKey?-direction:1; sortKey=i;filterView();
    el('results').querySelector('[data-sort="'+i+'"]').focus({preventScroll:true});
    return;
  }
  const row=event.target.closest('tr[data-pid]');
  if(row&&!event.target.closest('a')&&!window.getSelection().toString())showStudy(row.dataset.pid);
});
el('close').onclick=()=>inspector.close();
inspector.addEventListener('click',event=>{
  if(event.target===inspector && event.clientX<inspector.getBoundingClientRect().left)inspector.close();
});
document.addEventListener('keydown',event=>{
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'&&el('search')&&!inspector.open){
    event.preventDefault();el('search').focus();el('search').select();
  }
});
function openLocation(){
  const fragment=canonical(location.hash.slice(1));
  if(fragment==='main') { if(!el('tabs').querySelector('[aria-current]'))changeView(defaultView); return; }
  if(inspector.open)inspector.close();
  if(Object.hasOwn(reportsByID,fragment)){
    changeView('additional');
    showStudy(fragment);
    return;
  }
  const isRecord=Object.hasOwn(recordsByID,fragment);
  changeView(Object.hasOwn(views,fragment)?fragment:Object.hasOwn(studies,fragment)?'studies':isRecord?'review':defaultView);
  if(Object.hasOwn(studies,fragment)||isRecord)showStudy(fragment);
}
window.addEventListener('hashchange',openLocation);
openLocation();
