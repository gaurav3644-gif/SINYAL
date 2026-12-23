"use client";

import type { ReactNode } from "react";
import { motion, useReducedMotion } from "motion/react";

type RevealProps = {
  children: ReactNode;
  className?: string;
  delay?: number;
  onScroll?: boolean;
};

const visible = { opacity: 1, y: 0 };

export function HomeReveal({ children, className, delay = 0, onScroll = false }: RevealProps) {
  const reduceMotion = useReducedMotion();

  return <motion.div
    className={className}
    initial={reduceMotion ? false : { opacity: 0, y: 22 }}
    animate={onScroll || reduceMotion ? undefined : visible}
    whileInView={onScroll && !reduceMotion ? visible : undefined}
    viewport={onScroll ? { once: true, amount: 0.12 } : undefined}
    transition={{ duration: 0.65, delay, ease: [0.22, 1, 0.36, 1] }}
  >{children}</motion.div>;
}

export function HomeSectorCard({ children, index }: { children: ReactNode; index: number }) {
  const reduceMotion = useReducedMotion();

  return <motion.article
    className="sector-card"
    initial={reduceMotion ? false : { opacity: 0, y: 24 }}
    whileInView={reduceMotion ? undefined : visible}
    whileHover={reduceMotion ? undefined : { y: -6, scale: 1.015 }}
    viewport={{ once: true, amount: 0.2 }}
    transition={{ duration: 0.55, delay: index * 0.1, ease: [0.22, 1, 0.36, 1] }}
  >{children}</motion.article>;
}
