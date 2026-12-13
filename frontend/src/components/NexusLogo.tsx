import React from "react";

export const NexusLogo: React.FC<{ size?: number }> = ({ size = 28 }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 36 36"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-label="NEXUS logo"
  >
    <path
      d="M18 2.5L31.5 10.25V25.75L18 33.5L4.5 25.75V10.25L18 2.5Z"
      stroke="currentColor"
      strokeWidth="2"
      className="text-cyan-500"
    />
    <path
      d="M11.5 23.5V12.5L24.5 23.5V12.5"
      stroke="currentColor"
      strokeWidth="2.3"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="text-nexus-text"
    />
    <circle cx="11.5" cy="12.5" r="2" fill="currentColor" className="text-cyan-400" />
    <circle cx="24.5" cy="23.5" r="2" fill="currentColor" className="text-emerald-400" />
  </svg>
);
