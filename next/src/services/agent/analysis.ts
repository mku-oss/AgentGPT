export type Analysis = {
  reasoning: string;
  action: "reason" | "search" | "wikipedia" | "image" | "code" | "conclude" | "sid";
  arg: string;
};
