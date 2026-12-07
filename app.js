const DATA_URL = 'data/notices.json';
const ACTIONS_URL = 'https://github.com/le-0-a/my-housing/actions/workflows/update-notices.yml';
const $ = (selector) => document.querySelector(selector);
let notices = [];
let activeFilter = 'all';
let collectionPoll = null;
const today = new Date(); today.setHours(0,0,0,0);
const dateValue = (value) => value && value !== '확인 필요' ? new Date(`${value}T00:00:00`) : null;
function statusOf(item) {
  const start = dateValue(item.application_start), end = dateValue(item.application_end);
  if (end && end < today) return {label:'접수 마감', kind:'closed'};
  if (start && start > today) return {label:'접수 예정', kind:'upcoming'};
  if (start && (!end || end >= today)) return {label:'접수 중', kind:'open'};
  if (/마감/.test(item.source_status || '')) return {label:'접수 마감', kind:'closed'};
  if (/접수중|모집중|공고중/.test(item.source_status || '')) return {label:'원문 확인 필요', kind:''};
  return {label:'원문 확인 필요', kind:''};
}
const esc = (value='') => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function draw() {
  const open = notices.filter(n => statusOf(n).kind === 'open').length;
  const upcoming = notices.filter(n => statusOf(n).kind === 'upcoming').length;
  const closed = notices.filter(n => statusOf(n).kind === 'closed').length;
  $('#totalCount').textContent = notices.length; $('#openCount').textContent = open;
  $('#upcomingCount').textContent = upcoming; $('#closedCount').textContent = closed;
  let items = notices.filter(n => {
    if (activeFilter === 'all') return true;
    if (activeFilter === 'SH' || activeFilter === 'LH') return n.agency === activeFilter;
    if (activeFilter === 'youth-safe') return /청년안심/.test(n.title + n.housing_type);
    if (activeFilter === 'other') return !/행복주택|매입임대|청년안심/.test(n.title + n.housing_type);
    return (n.title + n.housing_type).includes(activeFilter);
  });
  const sort = $('#sortSelect').value;
  items.sort((a,b) => {
    const av = sort === 'latest' ? a.posted_at : sort === 'start' ? a.application_start : a.application_end;
    const bv = sort === 'latest' ? b.posted_at : sort === 'start' ? b.application_start : b.application_end;
    if (sort === 'latest') return (bv || '').localeCompare(av || '');
    const ax = av && av !== '확인 필요' ? av : '9999-99-99'; const bx = bv && bv !== '확인 필요' ? bv : '9999-99-99';
    return ax.localeCompare(bx);
  });
  $('#resultCount').textContent = `공고 ${items.length}건`;
  $('#listing').innerHTML = items.length ? items.map(n => {
    const state = statusOf(n);
    const when = v => v && v !== '확인 필요' ? esc(v) : '원문 확인 필요';
    return `<article class="card"><div><div class="badges"><span class="badge">${esc(n.agency)}</span><span class="badge type">${esc(n.housing_type || '공공임대')}</span></div><h3>${esc(n.title)}</h3><div class="dates"><span>접수 시작<b>${when(n.application_start)}</b></span><span>접수 마감<b>${when(n.application_end)}</b></span><span>공고일<b>${when(n.posted_at)}</b></span></div></div><span class="status ${state.kind}">${state.label}</span><a class="card-link" href="${esc(n.url)}" target="_blank" rel="noopener">공고 원문 바로가기 ↗</a></article>`;
  }).join('') : '<div class="empty">조건에 맞는 공고가 없습니다.</div>';
}
async function fetchData() {
  const response = await fetch(`${DATA_URL}?t=${Date.now()}`, {cache:'no-store'});
  if (!response.ok) throw new Error('데이터를 불러오지 못했습니다.');
  return response.json();
}
async function loadData() {
  try {
    const data = await fetchData(); notices = Array.isArray(data.notices) ? data.notices : [];
    $('#updatedAt').textContent = data.updated_at || '확인 필요'; draw();
  } catch (error) { $('#listing').innerHTML = `<div class="empty">${esc(error.message)}<br>잠시 후 다시 시도해 주세요.</div>`; }
}
function startCollection() {
  const previousUpdate = $('#updatedAt').textContent;
  window.open(ACTIONS_URL, '_blank', 'noopener,noreferrer');
  const status = $('#refreshStatus');
  status.hidden = false;
  status.textContent = 'GitHub Actions 화면에서 Run workflow를 누르세요. 수집과 배포가 끝나면 이 페이지가 자동으로 갱신됩니다.';
  if (collectionPoll) clearInterval(collectionPoll);
  let attempts = 0;
  collectionPoll = setInterval(async () => {
    attempts += 1;
    try {
      const data = await fetchData();
      if (data.updated_at && data.updated_at !== previousUpdate) {
        notices = Array.isArray(data.notices) ? data.notices : [];
        $('#updatedAt').textContent = data.updated_at;
        draw();
        status.textContent = '최신 공고 데이터를 불러왔습니다.';
        clearInterval(collectionPoll); collectionPoll = null;
      } else if (attempts >= 75) {
        status.textContent = '아직 새 데이터가 없습니다. Actions 실행이 완료됐는지 확인한 뒤 새로고침해 주세요.';
        clearInterval(collectionPoll); collectionPoll = null;
      }
    } catch {
      if (attempts >= 75) {
        status.textContent = '데이터 확인에 실패했습니다. Actions 실행이 끝난 뒤 페이지를 새로고침해 주세요.';
        clearInterval(collectionPoll); collectionPoll = null;
      }
    }
  }, 12000);
}
$('#filters').addEventListener('click', event => { const button=event.target.closest('button[data-filter]'); if(!button)return; activeFilter=button.dataset.filter; document.querySelectorAll('.filter').forEach(b=>b.classList.toggle('active',b===button)); draw(); });
$('#sortSelect').addEventListener('change', draw); $('#refreshButton').addEventListener('click', startCollection); loadData();
