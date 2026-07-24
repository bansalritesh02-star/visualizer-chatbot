if (typeof Object.hasOwn !== 'function') {
  Object.hasOwn = function hasOwnPolyfill(object: object, property: PropertyKey): boolean {
    return Object.prototype.hasOwnProperty.call(Object(object), property)
  }
}
