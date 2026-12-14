/** Приводить український номер до формату +380XXXXXXXXX. Повертає null, якщо номер неправильний. */
export function normalizeUaPhone(input: string): string | null {
  const digits = input.replace(/\D/g, "");
  let full: string;
  if (digits.length === 12 && digits.startsWith("380")) full = digits;
  else if (digits.length === 10 && digits.startsWith("0")) full = "38" + digits;
  else if (digits.length === 9) full = "380" + digits;
  else return null;
  return "+" + full;
}
