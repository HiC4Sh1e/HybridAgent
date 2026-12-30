"""Materialize the one shared implementation of both independently proposed R5 plans."""
from pathlib import Path

def encode_queue(s):
    s=s.replace('ids: list[int]', 'ids: list[int] | bytes', 1)
    s=s.replace('cfg, token_ids, remaining, stop):','cfg, token_ids, remaining, stop, chunked):')
    s=s.replace('ids = decode_ids(encode_ids(token_ids, cfg))','key = encode_ids(token_ids, cfg)')
    s=s.replace('cfg.max_seq_len - len(ids) + 1','cfg.max_seq_len - len(key) // 4 + 1')
    s=s.replace('return _Request(ids, remaining, stop)','return _Request(key if chunked else decode_ids(key), remaining, stop)')
    s=s.replace('self.engine.config, token_ids, max_new_tokens, eos_token_id)','self.engine.config, token_ids, max_new_tokens, eos_token_id, self.chunked_prefill)')
    s=s.replace('row["remaining"], row["eos_token_id"])','row["remaining"], row["eos_token_id"], self.chunked_prefill)')
    s=s.replace('token_ids=req.ids.copy(), remaining=req.remaining,','''token_ids=decode_ids(req.ids) if self.chunked_prefill else req.ids.copy(),
                          remaining=req.remaining,''')
    s=s.replace('len(pending[p["id"]].ids)):', 'len(pending[p["id"]].ids) // 4):')
    s=s.replace('while free and self.pending and budget:', 'while free and self.pending:')
    s=s.replace('            self._partial, hits, used = self.engine._admit_chunk(key, req.ids, self._partial, budget)','''            # An exact hit can still join this step after the last compute token.
            result = self.engine._admit_chunk(key, req.ids, self._partial, budget)
            if result is None:
                break
            self._partial, hits, used = result''')
    return s.replace('            req.ids.clear()', '            req.ids = []',1)

def engine_fn(s):
    i=s.index('    @torch.inference_mode()\n    def _admit_chunk')
    j=s.index('    @torch.inference_mode()',i+5)
    t=s[i:j].replace('rid, ids, partial','rid, key, partial')
    t=t.replace('Advance an already validated scheduler request without exposing a partial row.', 'Advance a validated encoded prompt. None means blocked without side effects.')
    t=t.replace('        if partial is None:\n            hit = self.prefixes.match(encode_ids(ids, self.config))','''        length = len(key) // 4
        if not budget and partial is not None:
            return None
        if partial is None:
            if budget:
                hit = self.prefixes.match(key)
            else:
                # A longest-prefix probe would touch a shorter, unadmitted key.
                entries = self.prefixes.entries
                hit = entries.get(key)
                if hit is None:
                    return None
                entries.move_to_end(key)''')
    t=t.replace('len(ids)','length').replace('encode_ids(ids[offset:end], self.config)','key[4 * offset:4 * end]')
    return i,j,t

def build_source(src):
    q=encode_queue((src/'scheduler.py').read_text(encoding='utf8')).replace('from .','from hybridinfer.core.')
    _,_,t=engine_fn((src/'engine.py').read_text(encoding='utf8'))
    return q+'''

import torch
from hybridinfer.core.engine import Engine
from hybridinfer.core.cache import Cursor


class ChunkEngine(Engine):
'''+t+'''def build(cfg, packed):
    return ContinuousBatcher(ChunkEngine(cfg, packed_decode=packed), chunked_prefill=True)
'''

if __name__=='__main__':
    for side in 'AB':
        p=Path('study/rounds/r005/implementation')/side/'candidate.py'
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(build_source(Path('source/hybridinfer/core')),encoding='utf8',newline='\n')
