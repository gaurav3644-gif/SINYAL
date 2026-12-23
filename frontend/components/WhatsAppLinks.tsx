const contacts = [
  { number: "+12052398219", href: "https://wa.me/12052398219" },
  { number: "+6282218459081", href: "https://wa.me/6282218459081" },
];

export default function WhatsAppLinks() {
  return <div className="whatsapp-links" aria-label="WhatsApp contacts">
    {contacts.map(({ number, href }) => <a key={href} href={href} target="_blank" rel="noopener noreferrer" aria-label={`Chat on WhatsApp: ${number}`}>
      <svg width="24" height="24" viewBox="0 0 32 32" aria-hidden="true" focusable="false"><path d="M16 3.5a12.5 12.5 0 0 0-10.8 18.8L3.5 28.5l6.4-1.7A12.5 12.5 0 1 0 16 3.5Z" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"/><path d="M10 9c-.5 0-1 .4-1.4 1-.4.6-.7 1.3-.7 2.1 0 3.5 4.5 8.7 8.4 10.2 2.2.9 4.6-.1 5.3-1.9.3-.7.2-1.2-.4-1.5l-2.4-1.1c-.4-.2-.7-.1-1 .2l-1.1 1.4c-1.8-.8-3.5-2.4-4.5-4.2l1.1-1.2c.3-.3.4-.7.2-1.1L12 9.8c-.2-.5-.5-.8-1-.8h-1Z" fill="currentColor"/></svg>
      <span>{number}</span>
    </a>)}
  </div>;
}
