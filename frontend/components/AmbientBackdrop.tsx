"use client";

export function AmbientBackdrop() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 -z-10 overflow-hidden select-none"
    >
      {/* Top-center warm champagne ambient wash */}
      <div
        className="absolute -top-[22%] left-1/2 h-[620px] w-[920px] -translate-x-1/2 rounded-full opacity-60 blur-3xl transition-opacity duration-500 dark:opacity-35"
        style={{
          background:
            "radial-gradient(ellipse at center, rgba(212, 175, 99, 0.22) 0%, rgba(212, 175, 99, 0.06) 45%, transparent 72%)",
        }}
      />

      {/* Subtle bottom-right cool slate counterpoint for glass refraction */}
      <div
        className="absolute -right-[12%] -bottom-[18%] h-[520px] w-[620px] rounded-full opacity-50 blur-3xl transition-opacity duration-500 dark:opacity-25"
        style={{
          background:
            "radial-gradient(ellipse at center, rgba(161, 161, 170, 0.18) 0%, rgba(113, 113, 122, 0.05) 50%, transparent 75%)",
        }}
      />

      {/* Subtle bottom-left warm accent */}
      <div
        className="absolute -bottom-[15%] -left-[10%] h-[420px] w-[480px] rounded-full opacity-40 blur-3xl transition-opacity duration-500 dark:opacity-20"
        style={{
          background:
            "radial-gradient(ellipse at center, rgba(212, 175, 99, 0.16) 0%, transparent 70%)",
        }}
      />

      {/* Fine architectural arc lines for clear glass to bend */}
      <svg
        className="absolute inset-0 h-full w-full opacity-[0.045] dark:opacity-[0.055]"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <pattern id="laabh-grid" width="64" height="64" patternUnits="userSpaceOnUse">
            <path
              d="M 64 0 L 0 0 0 64"
              fill="none"
              stroke="currentColor"
              strokeWidth="0.75"
            />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill="url(#laabh-grid)" />
      </svg>
    </div>
  );
}
