def cancel(self, request_id):
    if type(request_id) is not int and type(request_id) is not str:
        raise TypeError("request ID must be an integer or string")
    return _cancel_checked(self, request_id)


def _cancel_checked(self, request_id):
    if request_id in self.pending:
        if self._partial is not None and request_id == next(iter(self.pending)):
            self._partial = None
        del self.pending[request_id]
        return True
    if request_id in self.running:
        self.engine.release(request_id)
        del self.running[request_id]
        return True
    return False


def cancel_many(self, request_ids):
    """Cancel in order after validating every ID. Only input failures are atomic."""
    if type(request_ids) is not list and type(request_ids) is not tuple:
        request_ids = [rid for rid in request_ids]
    for rid in request_ids:
        if type(rid) is not int and type(rid) is not str:
            raise TypeError("request ID must be an integer or string")
    if len(request_ids) == 1:
        return [_cancel_checked(self, request_ids[0])]
    pop = self.pending.pop
    if self._partial is None and not self.running:
        return [pop(rid, None) is not None for rid in request_ids]
    head = next(iter(self.pending)) if self._partial is not None else None
    result = []
    for rid in request_ids:
        if pop(rid, None) is not None:
            if rid == head:
                self._partial = None
            result.append(True)
        elif rid in self.running:
            self.engine.release(rid)
            del self.running[rid]
            result.append(True)
        else:
            result.append(False)
    return result
