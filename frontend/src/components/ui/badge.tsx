import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary text-primary-foreground",
        secondary: "border-transparent bg-secondary text-secondary-foreground",
        outline: "border-border text-foreground",
        good: "border-transparent bg-[#0ca30c]/15 text-[#0ca30c] dark:bg-[#0ca30c]/20 dark:text-[#3ecf3e]",
        warning:
          "border-transparent bg-[#fab219]/20 text-[#8a5a00] dark:bg-[#fab219]/20 dark:text-[#fab219]",
        serious:
          "border-transparent bg-[#ec835a]/20 text-[#a13c17] dark:bg-[#ec835a]/20 dark:text-[#ec835a]",
        critical:
          "border-transparent bg-[#d03b3b]/15 text-[#d03b3b] dark:bg-[#d03b3b]/25 dark:text-[#ff7a7a]",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant, className }))} {...props} />;
}

export { Badge, badgeVariants };
