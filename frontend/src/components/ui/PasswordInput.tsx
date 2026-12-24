import React, { useRef, useState } from "react";
import { Eye, EyeOff } from "lucide-react";

interface PasswordInputProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  minLength?: number;
  required?: boolean;
  id?: string;
  name?: string;
  autoComplete?: string;
  ariaLabel?: string;
}

export const PasswordInput: React.FC<PasswordInputProps> = ({
  value,
  onChange,
  placeholder = "At least 6 characters",
  minLength,
  required,
  id,
  name,
  autoComplete,
  ariaLabel,
}) => {
  const [visible, setVisible] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const handleToggle = () => {
    const el = inputRef.current;
    const start = el?.selectionStart ?? null;
    const end = el?.selectionEnd ?? null;
    setVisible((prev) => !prev);
    requestAnimationFrame(() => {
      if (el) {
        el.focus();
        if (start !== null && end !== null) {
          try {
            el.setSelectionRange(start, end);
          } catch {
            // ignore if selection unsupported
          }
        }
      }
    });
  };

  return (
    <div className="relative">
      <input
        ref={inputRef}
        id={id}
        name={name}
        type={visible ? "text" : "password"}
        required={required}
        minLength={minLength}
        value={value}
        autoComplete={autoComplete}
        aria-label={ariaLabel}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full pl-3.5 pr-10 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
      />
      <button
        type="button"
        onClick={handleToggle}
        aria-label={visible ? "Hide password" : "Show password"}
        title={visible ? "Hide password" : "Show password"}
        className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded-lg text-[#6A5F5F] hover:text-[#EF654A] transition"
      >
        {visible ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
      </button>
    </div>
  );
};
