import { describe, expect, it } from 'vitest'
import { compile, ExprError } from './expr'

const ev = (s: string, env: Record<string, number> = {}) => compile(s, new Set(Object.keys(env))).eval(env)

describe('expr 受限表达式', () => {
  it('四则运算与优先级', () => {
    expect(ev('1 + 2 * 3')).toBe(7)
    expect(ev('(1 + 2) * 3')).toBe(9)
    expect(ev('10 / 4 - 1')).toBe(1.5)
    expect(ev('2 * 3 + 4 * 5')).toBe(26)
  })
  it('乘方右结合，且一元负号优先级低于乘方', () => {
    expect(ev('2 ^ 3 ^ 2')).toBe(512)
    expect(ev('-2 ^ 2')).toBe(-4)
    expect(ev('2 ^ -1')).toBe(0.5)
    expect(ev('--3')).toBe(3)
  })
  it('数字格式：小数、科学计数', () => {
    expect(ev('.5 + 0.25')).toBe(0.75)
    expect(ev('1e3 + 2.5E-1')).toBe(1000.25)
  })
  it('函数与常量', () => {
    expect(ev('sqrt(16)')).toBe(4)
    expect(ev('max(3, min(9, 5))')).toBe(5)
    expect(ev('clamp(15, 0, 10)')).toBe(10)
    expect(ev('2 * PI * sqrt(m / k)', { m: 0.5, k: 20 })).toBeCloseTo(2 * Math.PI * Math.sqrt(0.025), 12)
    expect(ev('cos(0) + E - E')).toBe(1)
  })
  it('引用已声明的名字', () => {
    expect(ev('-k * x / m', { k: 20, x: 0.3, m: 0.5 })).toBeCloseTo(-12, 12)
  })
  it('names 只返回用到的名字，不含常量与函数', () => {
    const c = compile('sqrt(a) + PI * b', new Set(['a', 'b', 'c']))
    expect(c.names.sort()).toEqual(['a', 'b'])
  })
  it('除零得到 Infinity / NaN，不抛异常', () => {
    expect(ev('1 / 0')).toBe(Infinity)
    expect(Number.isNaN(ev('0 / 0'))).toBe(true)
    expect(Number.isNaN(ev('sqrt(-1)'))).toBe(true)
  })
  it('未声明的名字报错', () => {
    expect(() => compile('x + 1', new Set())).toThrow(ExprError)
    expect(() => compile('x + 1', new Set())).toThrow(/未声明/)
  })
  it('拒绝危险写法：属性访问、调用全局对象、eval、字符串、赋值', () => {
    const allowed = new Set(['x'])
    for (const bad of ['x.constructor', 'constructor', 'window', 'eval(1)', 'Function("1")', '"a"', 'x = 1', 'x; 1', '[1]', '{}', 'x ? 1 : 2', 'x > 1', '`1`', "'a'", '__proto__', 'process.exit()']) {
      expect(() => compile(bad, allowed), bad).toThrow(ExprError)
    }
  })
  it('语法错误', () => {
    for (const bad of ['', '   ', '1 +', '(1 + 2', '1 2', ')', '* 3', 'sqrt', 'sqrt(', 'sqrt(1,2)', 'min(1)', 'clamp(1,2)']) {
      expect(() => compile(bad, new Set()), bad).toThrow(ExprError)
    }
  })
  it('函数名不能当变量，变量不能当函数调用', () => {
    expect(() => compile('sqrt + 1', new Set())).toThrow(/括号/)
    expect(() => compile('x(1)', new Set(['x']))).toThrow(/不支持的函数/)
  })
  it('表达式过长被拒绝', () => {
    expect(() => compile('1+'.repeat(150) + '1', new Set())).toThrow(/过长/)
  })
})

describe('min / max 可以接多个参数', () => {
  const ev2 = (s: string, env: Record<string, number> = {}) => compile(s, new Set(Object.keys(env))).eval(env)
  it('2～8 个参数；少于 2 个或多于 8 个报错', () => {
    expect(ev2('min(5, 3, 8, 4)')).toBe(3)
    expect(ev2('max(5, 3, 8, 4, 1)')).toBe(8)
    expect(ev2('min(a - 1, b - 2, c - 3)', { a: 5, b: 3, c: 9 })).toBe(1)
    expect(() => ev2('min(1)')).toThrow(/2～8/)
    expect(() => ev2('max(1,2,3,4,5,6,7,8,9)')).toThrow(/2～8/)
    expect(() => ev2('pow(1, 2, 3)')).toThrow(/需要 2 个参数/)
  })
})
