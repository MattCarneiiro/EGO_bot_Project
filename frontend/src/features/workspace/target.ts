/** Para onde o workspace deve ir: uma fonte e, opcionalmente, um ponto dentro dela. */
export type Target = {
  sourceId: string
  page?: number
  /** Trecho a destacar (ex.: o resultado de busca que levou até aqui). */
  highlight?: string
  /** Muda a cada navegação, para reagir mesmo quando a fonte é a mesma. */
  nonce: number
}

let counter = 0

export function makeTarget(sourceId: string, extra: Omit<Target, 'sourceId' | 'nonce'> = {}): Target {
  return { sourceId, ...extra, nonce: ++counter }
}
