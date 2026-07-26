"use client";

import React from "react";

export const AmbientCoffeeCanvas: React.FC = () => {
  return (
    <div className="absolute inset-0 w-full h-full pointer-events-none -z-10 overflow-hidden bg-[#FAF8F5]">
      {/* Premium Glassmorphic Mesh Gradients */}
      <div 
        className="absolute -top-[20%] -left-[10%] w-[60%] h-[60%] rounded-full filter blur-[120px] opacity-35"
        style={{
          background: "radial-gradient(circle, #C5A880 0%, rgba(197, 168, 128, 0) 70%)",
          animation: "driftSlow 25s infinite alternate ease-in-out"
        }}
      />
      <div 
        className="absolute -bottom-[20%] -right-[10%] w-[70%] h-[70%] rounded-full filter blur-[150px] opacity-25"
        style={{
          background: "radial-gradient(circle, #3E3027 0%, rgba(62, 48, 39, 0) 70%)",
          animation: "driftMid 30s infinite alternate ease-in-out"
        }}
      />
      <div 
        className="absolute top-[30%] left-[50%] w-[50%] h-[50%] rounded-full filter blur-[130px] opacity-20"
        style={{
          background: "radial-gradient(circle, #8D735E 0%, rgba(141, 115, 94, 0) 70%)",
          animation: "driftFast 20s infinite alternate ease-in-out"
        }}
      />
      
      {/* Safe embedded keyframe animations to prevent compile-time styled-jsx dependency */}
      <style>{`
        @keyframes driftSlow {
          0% { transform: translate(0, 0) rotate(0deg); }
          50% { transform: translate(40px, 60px) rotate(180deg); }
          100% { transform: translate(0, 0) rotate(360deg); }
        }
        @keyframes driftMid {
          0% { transform: translate(0, 0) rotate(0deg); }
          50% { transform: translate(-50px, -40px) rotate(-120deg); }
          100% { transform: translate(0, 0) rotate(360deg); }
        }
        @keyframes driftFast {
          0% { transform: translate(0, 0) scale(1); }
          50% { transform: translate(20px, -30px) scale(1.12); }
          100% { transform: translate(0, 0) scale(1); }
        }
      `}</style>
    </div>
  );
};
