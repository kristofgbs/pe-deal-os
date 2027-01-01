interface BrandMarkProps {
  size?: number;
  /** Cream field with ink glyph — for dark and claret surfaces. */
  inverted?: boolean;
  /** Bare cream emblem for claret panels, as on the covers. */
  variant?: "mark" | "emblem";
  className?: string;
}

/**
 * Praes monogram: a geometric block P on a square field with the claret
 * seal square. The emblem variant drops the field for use on claret panels.
 */
export default function BrandMark({
  size = 36,
  inverted = false,
  variant = "mark",
  className,
}: BrandMarkProps) {
  const emblem = variant === "emblem";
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
      {!emblem && (
        <rect width="64" height="64" fill={inverted ? "#f4efe4" : "#0c0e10"} />
      )}
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d={emblem ? "M10 10H42V42H22V56H10V10ZM22 22H30V30H22V22Z" : "M12 12H38V38H21V53H12V12ZM21 21H29V29H21V21Z"}
        fill={emblem || inverted ? (emblem ? "#f4efe4" : "#0c0e10") : "#f4efe4"}
      />
      <rect
        x={emblem ? 45 : 43}
        y={emblem ? 10 : 12}
        width="9"
        height="9"
        fill={emblem ? "#e2c4ba" : "#b33a46"}
      />
    </svg>
  );
}
