import * as React from "react";

import { cn } from "@/utils/cn";

export type LabelProps = React.LabelHTMLAttributes<HTMLLabelElement>;

const Label = React.forwardRef<HTMLLabelElement, LabelProps>(
  ({ className, ...props }, ref) => {
    return (
      <label
        ref={ref}
        className={cn(
          "block text-sm font-medium text-[#E4E4E7]",
          className
        )}
        {...props}
      />
    );
  }
);
Label.displayName = "Label";

export { Label };
