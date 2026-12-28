interface BrandMarkProps {
  size?: number;
  /** Bone field with ink glyph — for dark surfaces. */
  inverted?: boolean;
  className?: string;
}

/**
 * Praes monogram: a geometric block P on a square field with the oxblood
 * seal square. Pure geometry so it stays crisp at favicon size and in print.
 */
export default function BrandMark({ size = 36, inverted = false, className }: BrandMarkProps) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 64 64"
      aria-hidden="true"
      focusable="false"
      shapeRendering="geometricPrecision"
    >
      <rect width="64" height="64" fill={inverted ? "#f6f4ef" : "#0e0f10"} />
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M12 12H38V38H21V53H12V12ZM21 21H29V29H21V21Z"
        fill={inverted ? "#0e0f10" : "#f6f4ef"}
      />
      <rect x="43" y="12" width="9" height="9" fill="#8a1c24" />
    </svg>
  );
}
