import { useReducedMotion } from "@/hooks/useReducedMotion";

interface AnimatedHeadlineProps {
  lines: string[];
  className?: string;
}

export function AnimatedHeadline({ lines, className }: AnimatedHeadlineProps) {
  const reducedMotion = useReducedMotion();
  let runningCharIndex = 0;

  return (
    <h1 className={className} aria-label={lines.join(" ")}>
      {lines.map((line, lineIdx) => {
        const words = line.split(" ");
        return (
          <span key={`${line}-${lineIdx}`} className="block">
            {words.map((word, wordIdx) => (
              <span
                key={`${word}-${wordIdx}`}
                className="inline-block whitespace-nowrap"
              >
                {Array.from(word).map((char, charIdx) => {
                  const delayMs = reducedMotion ? 0 : runningCharIndex * 22;
                  runningCharIndex += 1;
                  return (
                    <span
                      key={`${char}-${charIdx}`}
                      className="hero-char"
                      style={
                        reducedMotion
                          ? undefined
                          : { animationDelay: `${delayMs}ms` }
                      }
                    >
                      {char}
                    </span>
                  );
                })}
                {wordIdx < words.length - 1 && (
                  <span aria-hidden="true">&nbsp;</span>
                )}
              </span>
            ))}
          </span>
        );
      })}
    </h1>
  );
}
