import { useEffect } from "react";

/** The tab title is what a screen reader announces when the page changes. */
export default function usePageTitle(title) {
  useEffect(() => {
    if (title) document.title = `${title} · כיתה של סוכנים`;
  }, [title]);
}
