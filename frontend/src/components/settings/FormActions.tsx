import { ReactNode } from "react";

type Props = {
  children: ReactNode;
  align?: "start" | "end";
};

export function FormActions({ children, align = "start" }: Props) {
  return <div className={`form-actions form-actions-${align}`}>{children}</div>;
}
