"use client";

export function BridgeMark({ size = 24, className = "" }: { size?: number; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      className={className}
    >
      <path
        d="M2 22h28M7 26V8m18 18V8M7 10c2.8 5.2 5.8 7.8 9 7.8s6.2-2.6 9-7.8M12 17v5m8-5v5"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
