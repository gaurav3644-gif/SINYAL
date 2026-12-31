"use client";

import Link from "next/link";
import { ChevronDown } from "lucide-react";
import { useEffect, useRef } from "react";

type Props = {
  username: string;
  csrfToken: string;
  accountMenuLabel: string;
  profileLabel: string;
  signOutLabel: string;
};

export default function HomeAccountMenu({ username, csrfToken, accountMenuLabel, profileLabel, signOutLabel }: Props) {
  const menu = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    function closeOnOutside(event: PointerEvent) {
      if (menu.current?.open && !menu.current.contains(event.target as Node)) menu.current.open = false;
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape" && menu.current?.open) {
        menu.current.open = false;
        menu.current.querySelector("summary")?.focus();
      }
    }
    document.addEventListener("pointerdown", closeOnOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);

  return <details className="home-account" ref={menu}>
    <summary aria-label={`${accountMenuLabel}: ${username}`}><span className="home-avatar" aria-hidden="true">{username.slice(0, 1).toUpperCase()}</span><span className="home-username" title={username}>{username}</span><ChevronDown size={16} aria-hidden="true"/></summary>
    <div className="home-account-menu"><Link href="/profil/">{profileLabel}</Link><form action="/keluar/" method="post"><input type="hidden" name="csrfmiddlewaretoken" value={csrfToken}/><input type="hidden" name="next" value="/"/><button type="submit">{signOutLabel}</button></form></div>
  </details>;
}
