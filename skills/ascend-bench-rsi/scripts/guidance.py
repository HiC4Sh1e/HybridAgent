"""Distinguish design preferences, practical parity, and shared limits."""
from dispatch import read,need,words
def assess(preferred,measured,statuses):
    # An invalid competing implementation cannot establish a positive treatment effect.
    both=set(statuses)=={'A','B'} and all(v=='ok' for v in statuses.values())
    acceptable=both and measured in ('tie','guided')
    if not both:state='quality_or_evidence_gap'
    elif measured=='tie':state='close'
    elif measured=='guided':state='better'
    elif measured=='plain':state='worse'
    else:state='unresolved'
    return dict(state=state,acceptable=acceptable,
        design_close=preferred=='tie',gain_observed=state=='better',
        improvement_claim=False,model_limit='unproven',
        next_step={'better':'独立复验，保护原有正确性','close':'接受接近，保留低成本路径，检查共同盲区后停止该题追优',
        'worse':'优先确认实现一致性和引导干扰','unresolved':'不改变题目，检查测量精度或保留未定',
        'quality_or_evidence_gap':'不得以双失败或缺少对照证明接近'}[state])

def shared_limit(record):
    # Calibration from retired materials only. Never changes primary scores.
    need(words(record.get('scope')) and words(record.get('evidence')),'scope and evidence required')
    gap=record.get('shared_gap')
    need(gap in ('observed','unknown','none'),'reference gap status')
    if gap=='unknown':return 'no_independent_reference'
    if gap=='none':return 'no_known_shared_gap'
    mode=record.get('probe')
    need(mode in ('not_run','cue_helped','data_helped','both_stalled','invalid'),'diagnostic mode')
    if mode=='both_stalled':
        if (record.get('fresh_pairs',0)>=2 and record.get('independent_reference') is True
            and record.get('evidence_sufficient') is True and record.get('budget_matched') is True):
            return 'possible_model_limit_stop'
        return 'shared_gap_unattributed'
    return dict(not_run='shared_gap_unattributed',cue_helped='test_guidance_candidate',
                data_helped='supply_missing_observation',invalid='check_contract')[mode]
if __name__=='__main__':
    import sys
    print(shared_limit(read(sys.argv[1])))
