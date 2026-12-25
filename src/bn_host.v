/* Host SPI port (docs/SPEC.md section 8). SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module bn_host (
    input  wire        clk, rst_n,
    input  wire        cs_n, sck, mosi,      // synchronised
    output wire        miso,
    output reg         we,                 // write strobe
    output reg         rp,                 // fetch the word at addr (it must be on rdata one cycle later)
    output reg         re,                 // the controller really reads that word, and it held an item: pop now
    output reg  [14:0] addr,
    output reg  [31:0] wdata,
    input  wire [31:0] rdata
);
  reg        sck_q, hdr, wr, rd1, rd2, inc, fresh, vld, vld2, p2, tw, nxt;
  reg [5:0]  n;
  reg [31:0] sh, so;
  wire rise = sck & ~sck_q & ~cs_n;
  wire fall = ~sck & sck_q & ~cs_n;
  // FIFO-like registers keep their address
  wire hold = ((addr[14:12] == 3'd1) & (addr[3:1] == 3'b010)) |
              ((addr[14:12] == 3'd2) & ((addr[3:0] == 4'd4) | (addr[3:0] == 4'd7)));
  // Queue registers carry two items per word: records (space 1 register 5) and bytes to send (space 1 register 4)
  wire isrx = (addr[14:12] == 3'd1) & (addr[2:0] == 3'd5);
  wire istx = (addr[14:12] == 3'd1) & (addr[3:0] == 4'd4);
  assign miso = so[31];
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      sck_q <= 1'b0; hdr <= 1'b1; wr <= 1'b0; rd1 <= 1'b0; rd2 <= 1'b0; inc <= 1'b0; fresh <= 1'b0; vld <= 1'b0; vld2 <= 1'b0; p2 <= 1'b0; tw <= 1'b0; nxt <= 1'b0; n <= 6'd0;
      sh <= 32'd0; so <= 32'd0; we <= 1'b0; rp <= 1'b0; re <= 1'b0; addr <= 15'd0; wdata <= 32'd0;
    end else begin
      sck_q <= sck;
      we <= 1'b0; rp <= 1'b0; re <= 1'b0; nxt <= 1'b0;
      rd1 <= rp;
      rd2 <= 1'b0; p2 <= 1'b0; tw <= 1'b0;
      inc <= we | nxt;
      if (inc & ~hold) addr[11:0] <= addr[11:0] + 12'd1;
      // bit 16 of a queue word says "valid". An item that arrives after this fetch must not be popped unseen.
      if (rd1) begin
        so <= isrx ? {rdata[16], 1'b0, rdata[13:0], 16'd0} : rdata;
        vld <= rdata[16]; vld2 <= 1'b0; fresh <= 1'b1;
        if (isrx & ~addr[3]) begin rd2 <= 1'b1; addr[3] <= 1'b1; end   // now fetch the second record (register 13)
      end else if (fall) begin
        fresh <= 1'b0;
        if (~fresh) so <= {so[30:0], 1'b0};
      end
      if (rd2) begin so[15:0] <= {rdata[16], 1'b0, rdata[13:0]}; vld2 <= rdata[16]; addr[3] <= 1'b0; end
      if (p2) re <= 1'b1;                                             // the second pop
      if (tw) begin we <= 1'b1; wdata <= {16'd0, sh[15:0]}; end       // the second byte
      if (cs_n) begin
        hdr <= 1'b1; n <= 6'd0; so <= 32'd0; fresh <= 1'b0;
      end else if (rise) begin
        sh <= {sh[30:0], mosi};
        n  <= n + 6'd1;
        if (hdr) begin
          if (n == 6'd15) begin
            wr <= sh[14]; addr <= {sh[13:0], mosi};
            hdr <= 1'b0; n <= sh[14] ? 6'd0 : 6'd24;   // reads: 8 dummy bits first
          end
        end else begin
          if (n == 6'd31) begin
            n <= 6'd0;
            if (wr) begin
              we <= 1'b1;
              if (istx & sh[30]) begin wdata <= {16'd0, sh[30:15]}; tw <= 1'b1; end
              else wdata <= {sh[30:0], mosi};
            end
            else rp <= 1'b1;
          end
          if (~wr & (n == 6'd0)) begin nxt <= 1'b1; re <= vld; p2 <= vld & vld2; end
        end
      end
    end
  end
endmodule
`default_nettype wire
