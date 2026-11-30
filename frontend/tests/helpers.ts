// Build an unsigned JWT-shaped token: jwt-decode only base64url-decodes the payload.
const b64url = (value: object) =>
  Buffer.from(JSON.stringify(value)).toString('base64').replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')

export const makeToken = (claims: { sub: string; role: string; id?: number; exp?: number }) =>
  [
    b64url({ alg: 'HS256', typ: 'JWT' }),
    b64url({ id: 1, exp: Math.floor(Date.now() / 1000) + 3600, ...claims }),
    'signature',
  ].join('.')

export const loginAs = (role: 'student' | 'professor' | 'manager', exp?: number) => {
  const email = `${role}@example.com`
  localStorage.setItem('token', makeToken({ sub: email, role, exp }))
  localStorage.setItem('user', JSON.stringify({ email, role }))
}

export const pdfFile = (name = 'rapport.pdf', size = 2048, type = 'application/pdf') => {
  const file = new File([new Uint8Array(Math.min(size, 4096))], name, { type })
  Object.defineProperty(file, 'size', { value: size })
  return file
}
