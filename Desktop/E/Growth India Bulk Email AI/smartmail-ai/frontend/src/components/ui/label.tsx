import * as React from "react";

import { cn } from "@/utils/cn";

export type LabelProps = React.LabelHTMLAttributes<HTMLLabelElement>;

const Label = React.forwardRef<HTMLLabelElement, LabelProps>(
  ({ className, ...props }, ref) => {
    return (
      <label
        ref={ref}
        className={cn(
          "block font-mono-light text-[11px] uppercase tracking-[0.14em] text-[#71717A]",
          className
        )}
        {...props}
      />
    );
  }
);
Label.displayName = "Label";

export { Label };
