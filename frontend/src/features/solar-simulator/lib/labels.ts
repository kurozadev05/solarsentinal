/** Label elements by name. The scene moves them every frame without a React render. */
export const labelElements = new Map<string, HTMLElement>();

export const regionLabel = (region: number) => `region-${region}`;

/** Ref callback that registers an element for as long as it is mounted. */
export function registerLabel(id: string) {
  return (element: HTMLElement | null) => {
    if (!element) return;
    labelElements.set(id, element);
    return () => void labelElements.delete(id);
  };
}
