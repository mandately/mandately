// A JSON object as the stack's reads and the rules files hold it: the one type and test every part and screen uses.
export type Obj = Record<string, unknown>;
export const isObj = (v: unknown): v is Obj => !!v && typeof v === "object" && !Array.isArray(v);
