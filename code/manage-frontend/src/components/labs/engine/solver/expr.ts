/**
 * 受限表达式解析与求值（12 §14.4）：
 * - 只支持四则、乘方、括号、白名单函数、常量与「已声明的名字」；
 * - 手写递归下降，**不使用 eval / new Function**，没有任何全局对象访问；
 * - 编译时检查名字与函数参数个数，求值时除零等得到 NaN / Infinity，不抛异常（由调用方检查有限性）。
 */
import { LIMITS } from '../spec/types'

export class ExprError extends Error {}

export type Env = Record<string, number>

export interface CompiledExpr {
  source: string
  /** 表达式用到的名字（不含常量与函数名） */
  names: string[]
  eval(env: Env): number
}

export const CONSTANTS: Readonly<Record<string, number>> = { PI: Math.PI, E: Math.E }

interface FuncDef { arity: number; fn: (...a: number[]) => number; /** 可变参数：参数个数为 arity ～ max（min / max 可以接多个条件） */ max?: number }
const FUNCS: Readonly<Record<string, FuncDef>> = {
  sqrt: { arity: 1, fn: Math.sqrt }, abs: { arity: 1, fn: Math.abs },
  sin: { arity: 1, fn: Math.sin }, cos: { arity: 1, fn: Math.cos }, tan: { arity: 1, fn: Math.tan },
  asin: { arity: 1, fn: Math.asin }, acos: { arity: 1, fn: Math.acos }, atan: { arity: 1, fn: Math.atan },
  exp: { arity: 1, fn: Math.exp }, ln: { arity: 1, fn: Math.log },
  floor: { arity: 1, fn: Math.floor }, ceil: { arity: 1, fn: Math.ceil }, sign: { arity: 1, fn: Math.sign },
  min: { arity: 2, max: 8, fn: Math.min }, max: { arity: 2, max: 8, fn: Math.max }, pow: { arity: 2, fn: Math.pow },
  clamp: { arity: 3, fn: (x, lo, hi) => Math.min(Math.max(x, lo), hi) },
  // 条件与取模：if(c, a, b) 当 c > 0 取 a 否则取 b（两个分支都会求值，所以不要在分支里放会除零的写法）；step(x) = x > 0 ? 1 : 0
  if: { arity: 3, fn: (c, a, b) => (c > 0 ? a : b) }, step: { arity: 1, fn: (x) => (x > 0 ? 1 : 0) },
  atan2: { arity: 2, fn: Math.atan2 }, mod: { arity: 2, fn: (a, b) => ((a % b) + b) % b },
}

/** 不能用作参数 / 状态 / 派生量名的保留字（含对象原型上的危险名字） */
export const RESERVED_NAMES: ReadonlySet<string> = new Set([
  ...Object.keys(FUNCS), ...Object.keys(CONSTANTS), 't',
  'constructor', 'prototype', '__proto__', 'toString', 'valueOf', 'hasOwnProperty',
])

export const NAME_RE = /^[A-Za-z][A-Za-z0-9_]{0,19}$/

type Node =
  | { k: 'num'; v: number }
  | { k: 'var'; name: string }
  | { k: 'neg'; a: Node }
  | { k: 'bin'; op: '+' | '-' | '*' | '/' | '^'; a: Node; b: Node }
  | { k: 'call'; fn: FuncDef; args: Node[] }

interface Token { t: 'num' | 'id' | 'op'; s: string; v?: number }

function tokenize(src: string): Token[] {
  const out: Token[] = []
  let i = 0
  while (i < src.length) {
    const c = src[i]
    if (c === ' ' || c === '\t') { i++; continue }
    if ((c >= '0' && c <= '9') || c === '.') {
      const m = /^(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?/.exec(src.slice(i))
      if (!m) throw new ExprError(`无法识别的数字：${src.slice(i, i + 6)}`)
      out.push({ t: 'num', s: m[0], v: Number(m[0]) }); i += m[0].length; continue
    }
    if (/[A-Za-z_]/.test(c)) {
      const m = /^[A-Za-z_][A-Za-z0-9_]*/.exec(src.slice(i))!
      out.push({ t: 'id', s: m[0] }); i += m[0].length; continue
    }
    if ('+-*/^(),'.includes(c)) { out.push({ t: 'op', s: c }); i++; continue }
    throw new ExprError(`不支持的字符「${c}」`)
  }
  return out
}

class Parser {
  private pos = 0
  readonly names = new Set<string>()
  constructor(private toks: Token[], private allowed: ReadonlySet<string>) {}

  private peek(): Token | undefined { return this.toks[this.pos] }
  private eatOp(s: string): boolean {
    const p = this.peek()
    if (p && p.t === 'op' && p.s === s) { this.pos++; return true }
    return false
  }
  private expectOp(s: string) { if (!this.eatOp(s)) throw new ExprError(`缺少「${s}」`) }

  parse(): Node {
    if (this.toks.length === 0) throw new ExprError('表达式为空')
    const n = this.expr()
    if (this.pos < this.toks.length) throw new ExprError(`多余的内容：${this.toks[this.pos].s}`)
    return n
  }
  private expr(): Node {
    let a = this.term()
    for (;;) {
      if (this.eatOp('+')) a = { k: 'bin', op: '+', a, b: this.term() }
      else if (this.eatOp('-')) a = { k: 'bin', op: '-', a, b: this.term() }
      else return a
    }
  }
  private term(): Node {
    let a = this.unary()
    for (;;) {
      if (this.eatOp('*')) a = { k: 'bin', op: '*', a, b: this.unary() }
      else if (this.eatOp('/')) a = { k: 'bin', op: '/', a, b: this.unary() }
      else return a
    }
  }
  /** 一元负号优先级低于乘方：-2^2 = -(2^2) */
  private unary(): Node {
    if (this.eatOp('-')) return { k: 'neg', a: this.unary() }
    if (this.eatOp('+')) return this.unary()
    return this.power()
  }
  private power(): Node {
    const base = this.primary()
    if (this.eatOp('^')) return { k: 'bin', op: '^', a: base, b: this.unary() }   // 右结合，指数可带负号
    return base
  }
  private primary(): Node {
    const p = this.peek()
    if (!p) throw new ExprError('表达式不完整')
    this.pos++
    if (p.t === 'num') return { k: 'num', v: p.v! }
    if (p.t === 'op' && p.s === '(') { const n = this.expr(); this.expectOp(')'); return n }
    if (p.t === 'id') {
      const nxt = this.peek()
      const isCall = !!nxt && nxt.t === 'op' && nxt.s === '('
      if (isCall) {
        const fn = Object.prototype.hasOwnProperty.call(FUNCS, p.s) ? FUNCS[p.s] : undefined
        if (!fn) throw new ExprError(`不支持的函数「${p.s}」`)
        this.pos++   // (
        const args: Node[] = []
        if (!this.eatOp(')')) {
          do { args.push(this.expr()) } while (this.eatOp(','))
          this.expectOp(')')
        }
        if (args.length < fn.arity || args.length > (fn.max ?? fn.arity)) throw new ExprError(`函数 ${p.s} 需要 ${fn.max ? `${fn.arity}～${fn.max}` : fn.arity} 个参数，实际 ${args.length} 个`)
        return { k: 'call', fn, args }
      }
      if (Object.prototype.hasOwnProperty.call(CONSTANTS, p.s)) return { k: 'num', v: CONSTANTS[p.s] }
      if (Object.prototype.hasOwnProperty.call(FUNCS, p.s)) throw new ExprError(`函数「${p.s}」后面要加括号`)
      if (!this.allowed.has(p.s)) throw new ExprError(`未声明的名字「${p.s}」`)
      this.names.add(p.s)
      return { k: 'var', name: p.s }
    }
    throw new ExprError(`意外的「${p.s}」`)
  }
}

function build(n: Node): (env: Env) => number {
  switch (n.k) {
    case 'num': { const v = n.v; return () => v }
    case 'var': { const name = n.name; return (env) => env[name] }
    case 'neg': { const a = build(n.a); return (env) => -a(env) }
    case 'call': {
      const fn = n.fn.fn
      const args = n.args.map(build)
      if (args.length === 1) { const a0 = args[0]; return (env) => fn(a0(env)) }
      return (env) => fn(...args.map((a) => a(env)))
    }
    case 'bin': {
      const a = build(n.a), b = build(n.b)
      switch (n.op) {
        case '+': return (env) => a(env) + b(env)
        case '-': return (env) => a(env) - b(env)
        case '*': return (env) => a(env) * b(env)
        case '/': return (env) => a(env) / b(env)
        default: return (env) => Math.pow(a(env), b(env))
      }
    }
  }
}

/** 编译表达式；`allowed` 为允许引用的名字集合。失败抛 ExprError */
export function compile(source: string, allowed: ReadonlySet<string>): CompiledExpr {
  if (typeof source !== 'string') throw new ExprError('表达式必须是字符串')
  if (source.length > LIMITS.MAX_EXPR_LEN) throw new ExprError(`表达式过长（上限 ${LIMITS.MAX_EXPR_LEN} 字符）`)
  const parser = new Parser(tokenize(source), allowed)
  const ast = parser.parse()
  const f = build(ast)
  return { source, names: [...parser.names], eval: f }
}
