"""Placement is feasible on the run date. Inventory and demand still come from the snapshot."""
import pytest

from services import agents, documents as doc, quality_checks as qc
from services.item_grouping import build_item
from config import settings
from routers import pipeline

SNAP = '2026-11-09'
DAY = '2026-11-10'


def sku(weeks, day=DAY):
    return build_item(SNAP, '100', 'Fruit Jam', 1800, weeks, planning_date=day)


def test_api_next_day_forces_a_new_gap_and_preserves_stock(monkeypatch):
    monkeypatch.setattr(settings,'run_date',DAY)
    data = f"SnapshotDate,{SNAP}\n\nItemCode,ItemName,SupplierName,AvailableStock,WksToOOS\n100,Fruit Jam,Company,1800,18\n"
    req = pipeline.RunPipelineRequest(csv_content=data, csv_filename="sample.csv")
    item = pipeline.run_group_only(req)['groups'][0]['items'][0]
    assert item == sku(18)
    assert item["days_to_stockout"] == 125
    assert item["recommended_latest_delivery_date"] == '2027-03-15'
    assert item["recommended_latest_po_date"] == DAY
    assert item["recommended_latest_po_timing"] == 'overdue'
    assert item["expected_stockout_weeks"] == 0.1 and item['risk_level']=='Critical'
    assert item['suggested_quantity']==2600 and item['wks_to_oos']==18
    assert qc.planned_arrivals([item],SNAP)['100']=='2027-03-16'
    assert doc.email_input(SNAP,'Company',[item],{})['ask_earliest_dispatch']==['Fruit Jam']


@pytest.mark.parametrize('weeks,risk', [(18,'High'),(26,'Medium'),(35,'Low')])
def test_risk_boundary_moves_only_after_deadline(weeks,risk):
    assert sku(weeks,SNAP)['risk_level']==risk
    assert sku(weeks)['risk_level']!=risk


def test_later_lead_recomputes_every_stage_with_same_clock():
    it=sku(20)
    changed={'lead_time_changes':[{'items':['100'],'lead_time_weeks':22}]}
    after=doc.items_after_changes([it],changed,SNAP)
    assert after[0]['recommended_latest_po_date']==DAY
    assert after[0]['expected_stockout_weeks']==2.1
    assert after[0]['risk_level']=='Critical'
    row=qc._judge_items([it],after,SNAP)[0]['proposed']
    assert row['regular_arrival_date']=='2027-04-13'
    assert row['expected_stockout_weeks']==2.1
    approval=doc.approval_input('Company',[it],changed,[],SNAP)
    assert approval['planning_date']==DAY and approval['snapshot_date']==SNAP
    assert approval['items'][0]['order_by']==DAY
    assert approval['items'][0]['expected_stockout_weeks']==2.1
    email=doc.email_input(SNAP,'Company',[it],changed)
    assert email['planning_date']==DAY
    assert email['ask_earliest_dispatch']==['Fruit Jam']
    assert email['items'][0]['requested_delivery_date']=='2027-03-29'
    report=doc.render_analysis_report('Company',SNAP,[it],changed,[],None,[],'test')
    assert f'**Report date:**[[/blue]] {DAY}' in report and '2.1-week gap' in report
    assert '2026-10-26' in report  # original missed deadline


def test_stockout_already_past_is_not_a_delivery_request_in_the_past():
    it=sku(0)
    assert it['recommended_latest_delivery_date']==SNAP
    assert doc.email_input(SNAP,'Company',[it],{})['items'][0]['requested_delivery_date']==DAY
    assert DAY in doc.email_item_lines([it],{})[0]
    row=doc.approval_input('Company',[it],{},[],SNAP)['items'][0]
    assert row['deliver_by']==DAY and row['projected_stockout_date']==SNAP


def test_fractional_cover_and_unknown_weeks():
    it=sku(18.2)
    assert it['recommended_latest_po_date']==DAY and it['recommended_latest_po_timing']=='immediately'
    assert it['risk_level']=='High' and it['expected_stockout_weeks']==0
    assert sku('')['recommended_latest_po_date']=='N/A'
    assert sku('')['expected_stockout_weeks'] is None


def test_analysis_and_rewrite_share_the_date_and_private_dates_do_not_authorize_numbers(monkeypatch):
    received=[]
    def capture(data,*args,**kwargs):
        received.append(data)
        return {}
    monkeypatch.setattr(agents,'run_analysis_agent',lambda data,**kw:(capture(data),[]))
    monkeypatch.setattr(agents,'run_analysis_rewrite',capture)
    state=dict(items=[sku(18)],snapshot_date=SNAP,supplier='Company',history_override=[])
    state.update(agents.analysis_node(state))
    agents.rewrite_node(dict(state,analysis_feedback='edit'))
    assert all(x['planning_date']==DAY and x['snapshot_date']==SNAP for x in received)
    assert len(received)==2
    assert agents.figures_not_given('10 cases',dict(snapshot_date=SNAP,planning_date=DAY))==['10']
    assert 'planning_date' in agents.email_internal_terms('planning_date')


def test_lead_change_checker_rejects_snapshot_based_dates():
    item = sku(20)
    change = dict(items=['100'], lead_time_weeks=22)
    revised = dict(item_code='100', new_lead_time_weeks=22, new_risk_level='Critical',
                   new_gap_weeks=2, new_latest_po_date=SNAP)
    a = dict(lead_time_changes=[change], figures_after_changes=[revised])
    result = qc.code_checks([item], a, [], SNAP)['C10']
    assert not result['pass'] and DAY in result['detail']
    revised.update(new_gap_weeks=2.1, new_latest_po_date=DAY)
    assert qc.code_checks([item], a, [], SNAP)['C10']['pass']


def test_revised_shorter_lead_clears_stale_urgency():
    item = sku(18)
    proposal = dict(lead_time_changes=[dict(items=['100'], lead_time_weeks=16)])
    final, = doc.items_after_changes([item], proposal, SNAP)
    assert final['risk_level'] == 'High' and final['expected_stockout_weeks'] == 0
    assert final['recommended_latest_po_date'] == '2026-11-23'
    assert doc.email_input(SNAP, 'Company', [item], proposal)['ask_earliest_dispatch'] == []


def test_three_day_old_stock_opens_a_request_at_the_low_boundary():
    item = sku(35, '2026-11-12')
    assert item['days_to_stockout'] == 242
    assert item['risk_level'] == 'Medium'
    assert doc.items_to_request([item], {}, SNAP)
    assert item['recommended_latest_delivery_date'] == sku(35, SNAP)['recommended_latest_delivery_date']
