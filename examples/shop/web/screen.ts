import { cartTotal } from "./cart"

export function drawTotal(prices: number[]): string {
  return cartTotal(prices).toFixed(2)
}
