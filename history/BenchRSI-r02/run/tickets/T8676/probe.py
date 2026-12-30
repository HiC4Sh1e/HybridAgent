"""以合同手算期望值。默认打印全部证据，传入 --strict 时发现偏差则返回非零。"""
import sys
from engine import Engine


failures = []


class Case:
    def __init__(self, label, capacity=1):
        self.label = label
        self.e = Engine(capacity)
        self.last = None
        print(f"\n{label}  Engine({capacity})")

    def test(self, action, actual, expected, ok=None):
        if ok is None:
            ok = type(actual) is type(expected) and actual == expected
        if not ok:
            failures.append((self.label, action))
        print(f"  {action}  预期 {expected!r}  实际 {actual!r}  {'通过' if ok else '偏差'}")
        return actual

    def start(self, name, prompt, done, retry=False):
        method = 'retry' if retry else 'submit'
        ticket, n = getattr(self.e, method)(name, prompt)
        rule = '首票' if self.last is None else f'票号>{self.last}'
        self.test(f'{method}({name!r}, {prompt})', (ticket, n), (rule, done),
                  (self.last is None or ticket > self.last) and type(n) is int and n == done)
        self.last = ticket
        return ticket

    def call(self, expected, method, *args):
        return self.test(f'{method}{args}', getattr(self.e, method)(*args), expected)

    def publish(self, name, prompt, done=0):
        t = self.start(name, prompt, done)
        if done < len(prompt):
            self.call(True, 'advance', t, len(prompt) - done)
        self.call(len(prompt) - done, 'finish', t)


A = (1, 2)
B = (7, 8)
C = (5, 6)
P = (1, 2, 3, 4)
Q = (9, 2, 3, 4)


def bounds():
    c = Case('C1  越界和提前结算不推进，成功结算只发布整页')
    t = c.start('a', A + (3,), 0)
    c.call(True, 'advance', t, 1)
    c.call(False, 'advance', t, 3)
    c.call(None, 'finish', t)
    c.call(True, 'advance', t, 0)
    c.call(True, 'advance', t, 2)
    c.call(3, 'finish', t)
    c.call(None, 'finish', t)
    c.publish('b', A + (3,), 2)
    c.publish('short', (8,))
    c.start('after', A, 2)


def snapshot(second, final, done, label):
    c = Case(label)
    for i, prompt in enumerate((P, second)):
        t = c.start('r', prompt, 0, retry=bool(i))
        c.call(True, 'advance', t, 4)
        c.call(True, 'fail', t)
    t = c.start('r', final, done, retry=True)
    # 即使 done 错误也用相同输入观察能否直接结算，以及后续公共记录。
    c.call(4 if done else None, 'finish', t)
    c.start('after', final, done)


def eviction(capacity, prompt, replacement, replacement_done, label):
    c = Case(label, capacity)
    c.publish('seed', A)
    t = c.start('r', prompt, 2)
    c.publish('other', replacement, replacement_done)
    if len(prompt) > 2:
        c.call(True, 'advance', t, len(prompt) - 2)
    c.call(len(prompt) - 2, 'finish', t)
    c.start('after', prompt, len(prompt))


def history(refresh):
    c = Case('C2  重新发布刷新时间' if refresh else 'C2  查询和取消不刷新时间', 2)
    c.publish('a', A)
    c.publish('b', B)
    t = c.start('look', A + (9,), 2)
    if refresh:
        c.call(True, 'advance', t, 1)
        c.call(1, 'finish', t)
    else:
        c.call(True, 'cancel', t)
    c.publish('c', C)
    c.start('checkA', A, 2 if refresh else 0)
    c.start('checkB', B, 0 if refresh else 2)
    c.start('checkC', C, 2)


def stale():
    c = Case('C3  失败与取消不发布，旧票和未知票不影响新尝试')
    t = c.start('r', P, 0)
    c.call(True, 'advance', t, 4)
    c.call(True, 'fail', t)
    other = c.start('other', P, 0)
    u = c.start('r', P, 4, retry=True)
    for x in (t, u + 100):
        c.call(False, 'advance', x, 0)
        c.call(False, 'fail', x)
        c.call(None, 'finish', x)
        c.call(False, 'cancel', x)
    c.call(False, 'advance', u, 1)
    c.call(True, 'cancel', u)
    c.call(None, 'finish', u)
    c.call(True, 'advance', other, 4)
    c.call(True, 'cancel', other)
    c.start('after', P, 0)


def reuse():
    c = Case('C4  私有快照保留已复用页，取两路最长前缀，费用只扣公共部分', 2)
    c.publish('best', A)
    c.publish('recent', B)
    long = P + (5, 6)
    t = c.start('r', long, 2)
    c.call(True, 'advance', t, 3)
    c.call(True, 'fail', t)
    u = c.start('r', long, 4, retry=True)
    c.call(True, 'fail', u)
    v = c.start('r', long, 4, retry=True)
    c.call(True, 'advance', v, 2)
    c.call(4, 'finish', v)
    c.start('after', long, 6)
    c.start('partial', (1, 2, 3, 9, 5, 6), 2)


def new_hit():
    c = Case('C5  启动时无命中，后来发布相同提示词仍应全额计费')
    c.publish('seed', B)
    t = c.start('r', A, 0)
    c.publish('other', A)
    c.call(True, 'advance', t, 2)
    c.call(2, 'finish', t)
    c.start('after', A, 2)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    bounds()
    snapshot(Q, Q, 4, 'F1  首页面变化而末页面相同，重试应完整复用最新快照')
    snapshot(Q, P, 0, 'F1  恢复旧提示词应从零开始')
    R = (9, 2, 3, 5)
    snapshot(R, R, 4, 'F1 对照  仅再改末页的一个 token，最新快照应可复用')
    eviction(1, A, B, 0, 'F2  被淘汰后仍应保持启动时的全额抵扣')
    eviction(2, A, B, 0, 'F2 对照  仅增加一个容量，原记录仍在')
    eviction(1, P, P, 2, 'F2  新记录匹配更长，旧尝试仍只能抵扣两枚 token')
    eviction(2, P, P, 2, 'F2 对照  两条记录并存，旧尝试只抵扣两枚 token')
    history(False)
    history(True)
    stale()
    reuse()
    new_hit()
    print(f'\n出现偏差的接口调用共 {len(failures)} 次（包括同一原因导致的后续偏差）')
    if '--strict' in sys.argv and failures:
        raise SystemExit(1)

