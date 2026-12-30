import { useEffect, useMemo, type DependencyList } from "react";

/** Create a GPU resource, and free its memory when it is replaced or unmounted. */
export function useDisposable<T extends { dispose: () => void }>(
  create: () => T,
  dependencies: DependencyList,
): T {
  // eslint-disable-next-line react-hooks/exhaustive-deps, react-hooks/use-memo -- caller's list
  const resource = useMemo(create, dependencies);
  useEffect(() => () => resource.dispose(), [resource]);
  return resource;
}
